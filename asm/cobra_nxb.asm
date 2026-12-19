; Cobra Painted scenery (1.5): the picture pack's reader page (page 44 = bank 22's lower page, at 0xE000 while it
; runs). Built by nexclash/cobra_enhanced.py. The shared reader (lib/nxb_reader.asm, docs/formats/NXB.md "A game's
; reader") first, then this game's job and its codec, nxc.cobra-stage-zx0@1: an entry is one stage's pages,
;   +0      n, the pages (2 to 6): the map, the ground (its palettes at 0x1800 and 0x1A00), then the tiles
;   +1      0
;   +2      six u16 lengths, the first n of them 1 or more, the others 0
;   +14     n ZX0 streams, one after another; stream k unpacks to exactly 8,192 bytes, stage page k (STAGE_PAGE + k)
; Each stream ends within the buffer page after the one it starts in (it is read through two pages). Kind 0, number
; = RoundNumber (0 City, 1 Country, 2 Factory). INF1 nxb=cobra-1986 cobra.stages.1 <choice> 22:1024.
    device zxspectrumnext
    org $e000
NXB_MAXE  equ 8
NXB_BUF   equ 52                ; pages 52-59 (banks 26-29): an entry as read, 64K at most
NXB_STACK equ pk_stack
STAGE_PAGE equ 46               ; pages 46-51 (banks 23-25): the stage pages
CS_HEAD   equ 14
    INCLUDE "lib/nxb_reader.asm"

pk_held:  db 255                ; the stage the stage pages hold (255: none, or being written)
pk_n:     db 0                  ; the entry's pages
pk_lens:  ds 12                 ; its streams' lengths
pk_at:    dw 0                  ; the next stream's place in the entry
pk_k:     db 0                  ; the stage page being unpacked

; nxb_job (nxb_run calls it): E = the round's stage. Its entry read into the stage pages, unless they hold it, the pack
; has none, or it fails (then the pages are as they were, and pk_held says what they hold).
nxb_job:
        ld a,(pk_held)
        cp e
        ret z                   ; the pages hold it
        ld c,e
        ld b,0                  ; BC = its number
        ld hl,0                 ; kind 0: the game's own places
        call nxb_find
        ret c                   ; no pack, not in it, or it failed before
        ld de,CS_HEAD+2         ; at least the header and two one-byte streams
        call nxb_load           ; the whole entry into the buffer, its CRC-32 checked the first time this session
        ret c
        call cs_check
        jp c,nxb_fail           ; not this codec: never read again this session
        ld a,255
        ld (pk_held),a          ; the pages hold no stage while they are written
        call cs_unpack
        ld a,(nxb_key)
        ld (pk_held),a
        ret

; cs_check: the entry in the buffer follows the codec. Carry if not.
cs_check:
        nextreg $56,NXB_BUF
        ld hl,$c000
        ld a,(hl)
        ld (pk_n),a
        cp 2
        ret c                   ; fewer than two pages
        cp 7
        ccf
        ret c                   ; more than six
        inc hl
        ld a,(hl)
        or a
        scf
        ret nz                  ; the reserved byte
        inc hl
        ld de,pk_lens
        ld bc,12
        ldir
        ld hl,CS_HEAD           ; HL = the stream's place in the entry
        ld ix,pk_lens
        ld a,(pk_n)
        ld b,a                  ; B = streams to check
        ld c,6
.v:     ld e,(ix+0)
        ld d,(ix+1)
        ld a,d
        or e
        scf
        ret z                   ; an empty stream
        push hl
        ld a,h
        and $1f
        ld h,a
        add hl,de               ; its end, from the start of its first page
        jr c,.no
        push bc
        ld bc,$4001
        or a
        sbc hl,bc
        pop bc
        jr nc,.no               ; past the second page
        pop hl
        add hl,de
        ret c                   ; past 64K
        inc ix
        inc ix
        dec c
        djnz .v
        ld a,c
        or a
        jr z,.sum               ; six streams: no lengths left over
.zero:  ld a,(ix+0)             ; the lengths after the n-th: 0
        or (ix+1)
        scf
        ret nz
        inc ix
        inc ix
        dec c
        jr nz,.zero
.sum:   ld de,(nxb_ent+8)
        or a
        sbc hl,de
        scf
        ret nz                  ; they do not add up to the entry
        or a
        ret
.no:    pop hl
        scf
        ret

; cs_unpack: stream k into stage page k, through slot 4; the stream's two buffer pages at slots 5 and 6.
cs_unpack:
        ld hl,CS_HEAD
        ld (pk_at),hl
        ld ix,pk_lens
        xor a
        ld (pk_k),a
.s:     add a,STAGE_PAGE
        nextreg $54,a
        ld hl,(pk_at)
        ld a,h
        rlca
        rlca
        rlca
        and 7
        add a,NXB_BUF
        nextreg $55,a           ; the stream's page and the next
        inc a
        nextreg $56,a
        ld a,h
        and $1f
        or $a0
        ld h,a
        ld de,$8000
        call dzx0
        ld hl,(pk_at)
        ld e,(ix+0)
        ld d,(ix+1)
        add hl,de
        ld (pk_at),hl
        inc ix
        inc ix
        ld a,(pk_n)
        ld b,a
        ld a,(pk_k)
        inc a
        ld (pk_k),a
        cp b
        jr nz,.s
        ret

        INCLUDE "lib/dzx0.inc"
pk_code_end:
        ASSERT pk_code_end <= pk_tstack - 32
pk_tstack equ $ff00             ; s_round's stack while it calls nxb_run: below nxb_run's own, from the page's top
pk_stack  equ $0000
        savebin "nxbpage.bin",$e000,pk_code_end-$e000

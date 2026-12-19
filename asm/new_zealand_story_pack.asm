; The New Zealand Story 1.7: "Painted scenery" from the picture pack beside the patch (docs/formats/NXB.md).
; Page 80 (bank 40's lower page), listed by every build: the shared reader (lib/nxb_reader.asm) and this game's job. The
; set-up of the builds with Painted scenery on maps it at slot 7 and calls nxb_run once, before the game runs; nothing is
; read during play. For each world whose entry is there and passes its checks:
;   - its tile set goes to its place in page 45, 67, 81 or 83, its colours and its levels' rows into page 81's tables
;     (new_zealand_story_backdrops.py): the bytes 1.2 to 1.6 carried in the .nex, so the drawing code is unchanged;
;   - the background paper of its levels' tiles (pages 46-66) becomes see-through, so that Layer 2 shows there.
; A world whose entry is missing, damaged or refused, or every world when there is no pack: its rows stay zero (no
; backdrop, new_zealand_story_backdrop.asm level_init) and its tiles as they are: the default build's look.
; An entry: codec nxc.nzs-backdrop-zx0@1:
;   +0    128: the colours of its four stages, 16 each, as NEXTREG 0x44 takes them
;   +128  5 x 4: its levels: the level's number, its stage, its floor (word); an unused one 255, 0, 0, 0
;   +148  the tile set's length (word)
;   +150  the tile set, one ZX0 stream
; GPL-3.0-or-later, as NexClash.
    DEVICE NOSLOT64K
    OPT --zxnext

    IFNDEF NEG_OPAQUE
NEG_OPAQUE = 0                  ; negative control: the background paper left opaque
    ENDIF

DIRPG   EQU 81                  ; palettes at 0x0100 (128 a world), levels at 0x0380 (4 a level)
LVBASE  EQU 46                  ; level n's page: SLOT[code] at 0x0300, ATTR[code] at 0x0400, its tiles at 0x0500
PK_BUF  EQU 84                  ; pages 84-91: Layer 2's own, empty until the first level is drawn; in no build's list
PK_ROWS EQU 128
PK_SIZE EQU 148
PK_ZX0  EQU 150
PK_LEAST EQU PK_ZX0+1

    ORG 0xE000
pk_page:
NXB_MAXE  EQU 8
NXB_BUF   EQU PK_BUF
NXB_STACK EQU 0x0000            ; this page's end
    INCLUDE "lib/nxb_reader.asm"

pk_world: db 0                  ; 1 to 5
pk_at:  dw 0                    ; its place: the offset in its page

nxb_job:
    ld a,1
.w: ld (pk_world),a
    call pk_one
    ld a,(pk_world)
    inc a
    cp 6
    jr nz,.w
    ret

; the world pk_world: read, checked, put in place. Carry: not there or refused (then marked failed).
pk_one:
    ld c,a
    ld b,0
    ld hl,0                     ; kind 0 (a place), number = the world
    call nxb_find
    ret c
    ld de,PK_LEAST
    call nxb_load
    ret c
    nextreg 0x55,PK_BUF
    nextreg 0x56,PK_BUF+1       ; the entry's first 16K at 0xA000
    call pk_check
    jp c,nxb_fail
    jp pk_put

; HL = the world's place in pk_place
pk_where:
    ld a,(pk_world)
    dec a
    ld e,a
    ld d,5
    mul d,e
    ld hl,pk_place
    add hl,de
    ret

; the entry against the codec -> carry: refused
pk_check:
    ld a,(nxb_ent+9)            ; its length: what slots 5 and 6 show
    cp 0x40
    ccf
    ret c
    ld hl,0xA000+PK_ROWS
    ld b,5
.r: ld a,(hl)
    inc a
    jr z,.u                     ; 255: unused
    cp 21+1
    ccf
    ret c                       ; no such level
    inc hl
    ld a,(hl)
    dec hl
    cp 4
    ccf
    ret c                       ; no such stage
.u: ld de,4
    add hl,de
    djnz .r
    call pk_where
    inc hl
    inc hl
    inc hl
    ld e,(hl)
    inc hl
    ld d,(hl)                   ; DE = the most bytes its place holds
    ld hl,(0xA000+PK_SIZE)
    ex de,hl
    or a
    sbc hl,de                   ; carry: more
    ret

; the entry into place (slot 4 the page written)
pk_put:
    call pk_where
    ld a,(hl)
    nextreg 0x54,a
    inc hl
    ld e,(hl)
    inc hl
    ld d,(hl)
    set 7,d                     ; its offset, at slot 4
    ld hl,0xA000+PK_ZX0
    call dzx0
    nextreg 0x54,DIRPG
    ld a,(pk_world)
    dec a
    ld e,a
    ld d,128
    mul d,e
    ld hl,0x8100
    add hl,de
    ex de,hl
    ld hl,0xA000
    ld bc,128
    ldir                        ; the colours
    ld hl,0xA000+PK_ROWS
    ld b,5
.r: push bc
    push hl
    ld a,(hl)
    cp 255
    call nz,pk_level
    pop hl
    ld de,4
    add hl,de
    pop bc
    djnz .r
    or a
    ret

; HL = a level's row: page 81's table, then the level's own tiles
pk_level:
    push af
    nextreg 0x54,DIRPG
    add a,a
    add a,a
    ld e,a
    ld d,0x83
    set 7,e                     ; DE = 0x8380 + 4 x the level (at most 0x83D0)
    ld a,(pk_world)
    ld (de),a
    inc hl
    inc de
    ld bc,3
    ldir
    pop af
    IF NEG_OPAQUE
    ret
    ENDIF
    add a,LVBASE
    nextreg 0x54,a
; every tile of a background char (ATTR 0: its type << 4): paper is colour 1 or 3 in both pixels of a byte, ink 2: the
; paper to 0, which the tilemap shows as see-through (NR 0x4C)
    ld de,0x8300                ; SLOT[code]
.c: ld a,(de)
    or a
    jr z,.n                     ; not in this level
    ld c,a
    inc d
    ld a,(de)                   ; ATTR[code]
    dec d
    or a
    jr nz,.n
    push de
    dec c
    ld e,c
    ld d,32
    mul d,e
    ld hl,0x8500
    add hl,de
    ld b,32
.b: ld a,(hl)
    ld c,a
    and 0x11
    add a,a
    cpl
    and c
    and 0x22
    ld (hl),a
    inc hl
    djnz .b
    pop de
.n: inc e
    jr nz,.c
    ret

    INCLUDE "pk_layout.inc"     ; pk_place: 5 x (page, offset, the most bytes), written by the build
    INCLUDE "lib/dzx0.inc"
pk_end:
    ASSERT pk_end <= 0xFF00     ; the reader's stack
    SAVEBIN "OUT.bin", pk_page, pk_end-pk_page

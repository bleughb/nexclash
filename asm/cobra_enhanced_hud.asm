; Cobra Enhanced colours: the instrument panel's live update (INCLUDEd by cobra_enhanced_display.asm).
; Tile definitions live in bank 7, mapped at A000 while this routine runs.
; Layout matches cobra_enhanced_hud.py: six rows of 27 tiles, spent glove sockets, 10 digits.
HUD_TILES equ $a600
HUD_ROW equ 27*32
HOLES equ $e000+6*HUD_ROW
DIGITS equ HOLES+3*12*32

hud_update:
    ld a,($a0eb)
    ld (duck_y),a
    ld a,($fcd8)
    ld (hud_lives),a
    ld a,($fcc8)
    or a
    jr z,.weapon
    ld a,($fcbf)
    and 3
.weapon:
    ld c,a
    ld a,(old_weapon)
    cp c
    ld a,c
    ld (old_weapon),a
    ld b,0
    jr z,.weapon_ok
    inc b
.weapon_ok:
    add a,HUD_PAGE               ; the weapon's panel picture
    nextreg $57,a
    nextreg $55,14
    ld a,(hud_lives)
    cp 5
    jr c,.lives
    ld a,4
.lives:
    ld c,a
    ld a,(old_lives)
    cp c
    jr nz,.refresh
    ld a,b
    or a
    jr z,.dynamic
.refresh:
    ld a,c
    ld (old_lives),a
    ld hl,$e000
    ld de,HUD_TILES
    ld bc,6*HUD_ROW
    ldir
    ld a,(old_lives)
    cp 4
    jr z,.digits
    ; Clear the spent gloves in the three rows of the plate.
    ld d,a
    ld e,96
    mul d,e
    ld hl,HOLES
    add hl,de
    ex de,hl
    ld hl,HUD_TILES+HUD_ROW-HOLES
    add hl,de
    ex de,hl                    ; HL source, DE destination
    ld a,(old_lives)
    neg
    add a,4
    push de
    ld d,a
    ld e,96
    mul d,e
    ld (.width+1),de
    pop de
    ld a,3
.clear:
    push hl
    push de
.width: ld bc,0
    ldir
    pop de
    pop hl
    add de,HUD_ROW
    add hl,12*32
    dec a
    jr nz,.clear
.digits:
    ld hl,old_score
    ld b,6
    ld a,255
.reset_score:
    ld (hl),a
    inc hl
    djnz .reset_score
    ld a,1
    ld (full_duck),a
    ld hl,duck_prev
    ld de,duck_prev+1
    ld bc,199
    ld (hl),255
    ldir
.dynamic:
    ld ix,old_score
    ld hl,$88e7
    ld de,HUD_TILES+4*HUD_ROW+6*32
    ld b,6
.score:
    ld a,(hl)
    cp (ix)
    jr z,.same
    ld (ix),a
    sub '0'
    cp 10
    jr nc,.same
    push hl
    push bc
    push de
    ld d,a
    ld e,32
    mul d,e
    ld hl,DIGITS
    add hl,de
    pop de
    push de
    ld bc,32
    ldir
    pop de
    pop bc
    pop hl
.same:
    inc hl
    inc ix
    add de,32
    djnz .score
    ld a,(old_weapon)
    or a
    ret z
    ; Compare the 200 live bitmap bytes. A changed byte updates exactly one
    ; eight-pixel span, using the original bitmask and the painted duck.
    ld ix,duck_prev
    ld hl,duck_rows
    ld a,(full_duck)
    or a
    ld a,40
    jr nz,.scan
    ; DissolveDuck changes eight rows and can wipe the preceding row.
    ld a,(duck_y)
    sub 153
    jr nc,.limit
    xor a
.limit:
    cp 32
    jr c,.offset
    ld a,31
.offset:
    ld e,a
    ld d,4
    mul d,e
    add hl,de                   ; four-byte row descriptors
    ld c,a
    ld b,0
    add ix,de
    add ix,bc                   ; five saved bitmap bytes per row
    ld a,9
.scan:
    ld (scan_left),a
    xor a
    ld (full_duck),a
.row:
    ld e,(hl)
    inc hl
    ld d,(hl)
    inc hl
    ld a,d
    or a
    ret z
    ld c,(hl)
    inc hl
    ld b,(hl)
    inc hl
    push hl
    ld (.from+1),bc
    ld a,5
.byte:
    push af
    ld a,(de)
    cp (ix)
    jr z,.next
    ld (ix),a
    ld c,a
    push de
.from: ld hl,0                  ; source address of the four packed pixel pairs
    push hl
    ld de,HUD_TILES-$e000
    add hl,de
    ex de,hl
    pop hl
    ld b,4
.pair:
    xor a
    rl c
    jr nc,.lo
    or $f0
.lo:
    rl c
    jr nc,.mask
    or $0f
.mask:
    and (hl)
    ld (de),a
    inc de
    inc hl
    djnz .pair
    pop de
.next:
    inc de
    inc ix
    ld hl,(.from+1)
    add hl,32
    ld (.from+1),hl
    pop af
    dec a
    jr nz,.byte
    pop hl
    ld a,(scan_left)
    dec a
    ld (scan_left),a
    jp nz,.row
    ret

old_weapon: db 255
old_lives: db 255
hud_lives: db 0
duck_y: db 0
full_duck: db 0
scan_left: db 0
old_score: ds 6
duck_prev: ds 200
duck_rows:
    dup 40, row
        dw $4000+(((152+row)&$c0)<<5)+(((152+row)&7)<<8)+(((152+row)&$38)<<2)+17
        dw $e000+((row+4)/8)*HUD_ROW+14*32+((row+4)&7)*4
    edup
    dw 0

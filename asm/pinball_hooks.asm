; Pinball Wizard (CP Software, 16K) - the ball and the four flippers as hardware sprites (games/pinball.md).
; Every game address is a SITE_* name (docs/sites/pinball.json); hardware values are HW_* names.
; The screen is the game's collision map: it tests the ball's next edge and a flipper's sweep against the pixels. So the game
; keeps drawing its ball and flippers on the ULA screen, and the sprites lie exactly over them:
; - the ball moves one pixel a step, up, down, left or right. Its sprite has the ball's 21 pixels and a 1-pixel outline, so the
;   pixels a step adds lie under the outline of the sprite still at the old place; the hook at the step's end moves the sprite;
; - the flippers' two poses: a pose's sprites go on when the game has drawn it and off when it starts to erase it.
; The hooks lie in RAM the 16K game never uses. They run at the game's own speed and use no port, only NEXTREG n,A.

        DEVICE ZXSPECTRUMNEXT

BALL    EQU 0           ; not-address: the ball's sprite; the flippers' are 1-8 (sprite 0 lies behind them: see setup)
SEL     EQU 0x34        ; NextREG: the sprite number, then X, Y, attribute 2, attribute 3
XREG    EQU 0x35
YREG    EQU 0x36
AREG    EQU 0x37
SREG    EQU 0x38

        ORG 0x8000      ; not-address: the hooks' place (docs/sites/pinball.json, scratch.area)
; The variables are never 0, the value of this RAM in the game: a check that compares RAM then always knows them as the build's.
bx:     DB 1            ; the ball's box x + 1 (1-255); its sprite's x is 30 more
by:     DB 1            ; sprite y
; the way out of a step that moved: A = 0 and the flags of the loop's last compare, as the game leaves them
        MACRO LEAVE n
        ld a,n
        cp n
        ld a,0
        ret
        ENDM

b_right:
        ld a,(bx)
        inc a
        ld (bx),a
        add a,30
        nextreg XREG,a
        call z,.msb             ; x = 256
        LEAVE 10
.msb:   nextreg AREG,1
        ret
b_left: ld a,(bx)
        dec a
        ld (bx),a
        add a,30
        nextreg XREG,a
        inc a
        call z,.msb             ; x = 255
        LEAVE 4
.msb:   nextreg AREG,0
        ret
b_up:   ld a,(by)
        dec a
        ld (by),a
        nextreg YREG,a
        LEAVE 7
b_down: ld a,(by)
        inc a
        ld (by),a
        nextreg YREG,a
        LEAVE 1

; a ball is drawn anew: its place from the first pixel of its edge list (box x + 4, y + 2), then shown
b_new:  call SITE_LOCAL_BALL_DRAW
        push af
        push bc
        push hl
        ld hl,(SITE_LOCAL_BALL_EDGE)    ; L = address high, H = low
        ld a,l
        and 7
        ld b,a
        ld a,l
        and 0x18
        add a,a
        add a,a
        add a,a
        or b
        ld b,a
        ld a,h
        and 0xE0
        rrca
        rrca
        or b                    ; the pixel's line
        add a,32 - 2 - 1        ; the box begins 2 lines above it, the outline one more
        ld (by),a
        nextreg YREG,a
        ld a,h
        and 31
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(SITE_LOCAL_BALL_EDGE + 2)
.bit:   rlca
        jr c,.at
        inc b
        jr .bit
.at:    ld a,b
        sub 4 - 1               ; the box begins 4 pixels left of it
        ld (bx),a
        add a,30                ; the outline one more, the sprite field 32
        nextreg XREG,a
        ld a,0
        rla                     ; the carry: x bit 8
        nextreg AREG,a
        nextreg SREG,0x80
        pop hl
        pop bc
        pop af
        ret
; the plunger is pulled: its picture has the ball in its lines 1-5 and moves down a line at a time; the ball's sprite goes with it.
; (Let go, the game draws the ball anew at its place: b_new)
b_pull: call SITE_LOCAL_PLUNGER_PICTURE
        push af
        push bc
        push hl
        ld hl,(SITE_LOCAL_PLUNGER_AT)
        ld a,h
        and 0x18
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,h
        and 7
        or b
        ld b,a
        ld a,l
        and 0xE0
        rrca
        rrca
        or b                    ; the picture's first line
        add a,32                ; the ball begins a line below it, the outline a line above the ball
        ld (by),a
        nextreg YREG,a
        pop hl
        pop bc
        pop af
        ret
; the lost ball is erased: CALL the flippers to rest
b_sprite_off: nextreg SREG,0
        jp SITE_LOCAL_FLIPPER_REST

; CALL the drawing of two flippers, then the pose's sprites on
f_draw: call SITE_LOCAL_FLIPPER_DRAW
        push af
        push hl
        ld l,0x81
        call pose
        pop hl
        pop af
        ret
; CALL the erasing of two flippers: the pose's sprites off first
f_erase:
        push af
        push hl
        ld l,1
        call pose
        pop hl
        pop af
        jp SITE_LOCAL_FLIPPER_ERASE
; the four sprites of the pose whose cells IX names: L = 0x81 shown, 1 not shown. A, H, L, F lost
pose:   ld a,ixl                ; cells at 0xA0 raised, 0xE0 at rest; high byte: left, right
        and 0x40
        ld h,a
        ld a,ixh
        and 4
        jr z,.left
        ld a,8                  ; not-address: entries
.left:  bit 6,h
        jr z,.up
        add a,4
.up:    push de
        push bc
        ld h,a                  ; first sprite - 1 of the pose: 0, 4, 8, 12
        rrca
        rrca
        and 3
        ld de,state
        add a,e
        ld e,a
        ld a,(de)
        cp l
        jr z,.same
        ld a,l
        ld (de),a
        dec l                   ; attribute 3, the pattern bits added below
        ld b,4
        ld a,h
        inc a
.l:     nextreg SEL,a
        ld c,a
        dec a
        and 13                  ; both flippers of a pair have the same two pictures
        ld h,a
        srl a
        and 6                   ; pose x 2
        bit 0,h
        jr z,.p
        inc a
.p:     inc a                   ; pattern 0 is the ball
        or l
        nextreg SREG,a
        ld a,c
        inc a
        djnz .l
        nextreg SEL,BALL
.same:  pop bc
        pop de
        ret
state:  DB 1,1,1,1              ; what was last asked for each pose
ram_end:

        ORG 0x8200      ; not-address: tables the build makes: 9 patterns of 256 bytes, then places
patterns: DS 9 * 256            ; not-address: the ball; left raised, left rest, right raised, right rest: 2 each
places: DS 16 * 2               ; not-address: x, y of the 16 flipper sprites
data_end:

; ---- start-up: patterns, places, the sprite layer on ----------------------------------------------------------------------
        ORG 0xD000      ; not-address: the loader stub's setup origin
setup:  nextreg 0x4B,0xE3       ; transparent index
        ld bc,0x303B            ; not-address: the sprite slot port
        xor a
        out (c),a
        ld hl,patterns
        ld bc,0x005B            ; not-address: the pattern port
        ld a,9
.p:     otir
        dec a
        jr nz,.p
.off:   nextreg SEL,a
        nextreg AREG,0
        nextreg SREG,0
        inc a
        cp 128
        jr nz,.off
        ld hl,places
        ld b,16
        ld c,1
.f:     ld a,c
        nextreg SEL,a
        ld a,(hl)
        inc hl
        nextreg XREG,a
        ld a,(hl)
        inc hl
        nextreg YREG,a
        inc c
        djnz .f
        nextreg SEL,BALL        ; the hooks find it selected and leave it so
        nextreg 0x1C,2          ; sprite clip index reset
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x41       ; sprites on, over the ULA, sprite 0 on top
        ret
setup_end:

        SAVEBIN "pinball_ram.bin",0x8000,ram_end-0x8000         ; not-address: the hooks, as above
        SAVEBIN "pinball_setup.bin",0xD000,setup_end-0xD000     ; not-address: the setup origin, as above

; Mad Mix Game (Topo Soft, 1988, 128K) - every figure of the scrolling view as hardware sprites (games/mad_mix_game.md).
; Every game address is a SITE_* name (docs/sites/mad_mix_game.json); hardware values are HW_* names.
; The game queues its figures (0x91D0: place, picture, direction; at most 10), and its interrupt handler then copies the whole
; view to the screen and masks the queued figures over it. The patch leaves all of that running, in its own time:
; - the plotter's AND E / OR D are AND A / OR A: every store writes back the byte it read, so no figure is on the ULA;
; - e_note (in the queue routine, interrupts off there): place, picture and direction of the figure just queued, kept in the
;   hook page beside the game's own record of it;
; - e_show (the handler's CALL of the plotter, just after the copy, before the beam reaches the view): the sprites of the
;   queued figures in one burst, in queue order (later = in front), the ones left over hidden, their patterns sent (192 parts
;   are more than the sprite memory holds, so an update sends its own: 256 T a part), then the game's plotter.
;   The lives in the panel are queued too: those are drawn on the ULA here, as the game does. The plotter then runs at 28 MHz
;   and e_after waits out its own time, less the time the hooks took;
; - e_hide (the frame and the menu are drawn): every sprite hidden.
; The code, its variables and its tables are one RAM page at slot 1 for the whole run: the game reads no ROM above 0x1FFF, its
; handler nothing in slot 1, and nothing pages. The game's memory holds nothing of the build but its patched bytes.
; The game reads R for its ghosts' choices: every hook gives R back as the original leaves it.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

CODE    EQU 0x2000      ; not-address: the hook page, at slot 1 for the whole run
SIDE    EQU 0x2400      ; not-address: a queued figure's x, flags, y, picture (2 bytes), at its game record's low address byte
INFO    EQU 0x2800      ; not-address: 64 pictures x (not mirrored, mirrored) x 16 bytes, written by the build: parts, Next
                        ; page and address of its patterns, palette offset and mirror, 4 x (x, y) to add, turns its patterns cost
V_OLD   EQU 0x2500      ; not-address: sprites shown
V_SPD   EQU 0x2501      ; not-address: the caller's speed
V_R     EQU 0x2502      ; not-address: R at e_show's start
V_PAD   EQU 0x2503      ; not-address: 2 bytes: turns of 26 T to wait after the plotter (signed)
PADT    EQU 0x2600      ; not-address: 13 words, by row pairs: the turns a figure adds, written by the build
PADFIX  EQU 0x2620      ; not-address: a word: the turns an update starts with (less than 0: what the hooks cost), by the build
V_LP    EQU 0x2505      ; not-address: 2 bytes: the next place in LIST
LIST    EQU 0x2510      ; not-address: 10 words: the INFO lines of the figures shown
MOST    EQU 40          ; not-address: sprites of a full queue
RECSIZE EQU 10          ; not-address: the game's record, and so the side table's step
SCARED  EQU 3               ; not-address: the frightened ghosts' palette group
ATTRP   EQU 0x57        ; not-address: the sprite attribute port
PANEL0  EQU 0x90        ; not-address: y from here to PANEL1 is queued by the panel only (a view figure is refused there)
PANEL1  EQU 0xE0        ; not-address

        ORG CODE
; ---- local.queue.place (CALL): IX = the new record, HL = the picture's flags; DE and BC are free, interrupts are off --
; R: read 3 M1s after the site, the original is 1 on, 2 follow LD R,A: 1 - 2 - 3
e_note: ld a,r
        ld c,a
        ld d,high SIDE
        ld e,ixl
        ld a,(SITE_LOCAL_QUEUE_X)
        ld (de),a
        inc e
        ld a,(hl)
        ld (de),a
        inc e
        ld a,(SITE_LOCAL_QUEUE_Y)
        ld (de),a
        inc e
        ld a,l
        ld (de),a
        inc e
        ld a,h
        ld (de),a
        ld a,c
.rn:    sub 4
        xor c
        and 0x7F
        xor c                   ; bit 7 of R never counts
        ld r,a
        ld a,(SITE_LOCAL_QUEUE_X)
        ret

; ---- local.show.call (CALL, in the handler, interrupts off): every register but SP is free ----------------------------
e_show: ld a,r
        ld (V_R),a
        HLIB_SPEED_IN_ABC V_SPD
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a               ; attributes from sprite 0 on
        ld iyl,a                ; IYl = sprites sent
        ld hl,(PADFIX)
        ld (V_PAD),hl
        ld hl,LIST
        ld (V_LP),hl
        ld a,(SITE_LOCAL_QUEUE_COUNT)
        or a
        jp z,.rest
        ld iyh,a                ; IYh = figures left
        ld a,(SITE_LOCAL_VIEW_COLOUR)
        ld b,a
        rrca
        rrca
        rrca
        xor b
        and 7
        jp z,.rest              ; the view's ink is its paper (a fade's last step): the original shows no figure
        ld ix,SIDE + low SITE_FIGURE_TABLE
.fig:   ld a,(ix+2)
        cp PANEL0
        jr c,.view
        cp PANEL1
        jp c,.lives
.view:  ld c,a                  ; C = y
        ld l,(ix+3)
        ld h,(ix+4)
        ld de,-(SITE_GFX_TABLE + 2)
        add hl,de               ; HL = 4 * picture
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,INFO
        add hl,de
        bit 7,(ix+1)
        jr z,.fac
        ld a,l
        add a,16
        ld l,a
.fac:   ex de,hl
        ld hl,(V_LP)
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld (V_LP),hl
        ex de,hl
        ld b,(hl)               ; B = parts; bit 7: a hunting ghost
        ld a,l
        add a,4
        ld l,a
        ld d,(hl)               ; D = palette offset and mirror
        inc l
        bit 7,b
        call nz,.ghost
        ld e,(ix+0)             ; E = x
.part:  ld a,(hl)
        inc l
        add a,e
        out (ATTRP),a
        sbc a,a
        and 1                   ; bit 8 of x
        or d
        ex af,af'
        ld a,(hl)
        inc l
        add a,c
        out (ATTRP),a
        ex af,af'
        out (ATTRP),a
        ld a,iyl                ; sprite n shows pattern n
        scf
        rra
        set 6,a
        out (ATTRP),a
        ld a,1
        rra
        rra                     ; bit 7, and the pattern's odd half in bit 6
        out (ATTRP),a
        inc iyl
        djnz .part
        ld a,l
        or 15
        ld l,a
        ld d,(hl)
        dec l
        ld e,(hl)               ; the turns its patterns cost (less than 0)
        ld hl,(V_PAD)
        add hl,de
        ld (V_PAD),hl
.next:  ld d,high SITE_FIGURE_TABLE
        ld a,ixl
        add a,4
        ld e,a
        ld a,(de)               ; the record's row pairs, 1 to 12
        add a,a
        ld l,a
        ld h,high PADT
        ld e,(hl)
        inc l
        ld d,(hl)
        ld hl,(V_PAD)
        add hl,de
        ld (V_PAD),hl
        ld de,RECSIZE
        add ix,de
        dec iyh
        jp nz,.fig
.rest:  ld a,(V_OLD)
        sub iyl
        jr c,.done
        jr z,.done
        ld b,a
        xor a
.hd:    out (ATTRP),a           ; four bytes a sprite not shown (attribute 3 bit 6 clear)
        out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        djnz .hd
.done:  ld a,iyl
        ld (V_OLD),a
        call scenery
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a               ; patterns from 0 on, in the sprites' order
        ld hl,LIST
.send:  ld de,(V_LP)
        or a
        sbc hl,de
        add hl,de
        jr nc,.sent
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        push hl
        ex de,hl
        ld d,(hl)               ; D = parts
        res 7,d
        inc l
        ld a,(hl)
        nextreg HW_NR_MMU0,a    ; the patterns' page at slot 0: interrupts are off, the game reads no ROM until it is back
        inc l
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
.one:   call out128
        dec d
        jr nz,.one
        pop hl
        jr .send
.sent:  nextreg HW_NR_MMU0,0xFF
        ld a,(V_R)              ; read 3 M1s after the site, the original is 1 on, 1 follows LD R,A (the JP)
        ld c,a
.rs:    sub 3
        xor c
        and 0x7F
        xor c
        ld r,a
        jp SITE_PLOTTER_ENTRY   ; at 28 MHz: it shows nothing now. e_after waits until its own time has passed
.lives: call lives
        jp .next
; a hunter's picture while the ghosts are frightened (from behind there is one picture for both; for the last 50 updates the
; game shows both faces in turn as a warning): the ghost can be eaten, so it keeps the frightened colour till that is over
.ghost: res 7,b
        ld a,(SITE_LOCAL_FRIGHT)
        or a
        ret z
        ld a,d
        and 0x0F
        or SCARED<<4
        ld d,a
        ret
; ---- after the plotter (JP over the handler's XOR A / OUT (0xFF),A; its RET is here): the caller's speed back, then the wait
; that makes copy, sprites and plotter last as long as the original's, less what e_note took: no update is late for its HALT.
; R: read 3 M1s after the site, the original's RET is 2 on, 1 follows LD R,A before it: 2 - 1 - 3 --------------------------
e_after: ld a,r
        ld c,a
        HLIB_SPEED_OUT_A V_SPD
        ld de,(V_PAD)
        bit 7,d
        jr nz,.late
        ld a,d
        or e
        jr z,.late
.wait:  dec de
        ld a,d
        or e
        jr nz,.wait
.late:  ld a,c
.ra:    sub 2
        xor c
        and 0x7F
        xor c
        ld r,a
        xor a
        ret

; 128 bytes from HL to the pattern port
out128: ld c,0x5B               ; not-address: the sprite pattern port
        DUP 128
        outi
        EDUP
        ret

; painted scenery can be added here later: called once an update, after the copy
scenery: ret

; a figure of the panel, on the ULA with the game's own shifted picture: 2 rows a turn, the second right to left
lives:  ld h,high SITE_FIGURE_TABLE
        ld a,ixl
        add a,2
        ld l,a
        ld e,(hl)
        inc l
        ld d,(hl)
        inc l
        ld b,(hl)               ; row pairs
        inc l
        ld a,(hl)
        inc l
        ld h,(hl)
        ld l,a
        ex de,hl                ; HL = screen, DE = (mask, graphic) bytes
.row:   call .byte
        inc l
        call .byte
        inc l
        call .byte
        inc h
        call .byte
        dec l
        call .byte
        dec l
        call .byte
        inc h
        ld a,h
        and 6
        jr nz,.on
        ld a,l
        add a,32
        ld l,a
        jr c,.on
        ld a,h
        sub 8
        ld h,a
.on:    djnz .row
        ret
.byte:  ld a,(de)
        inc de
        and (hl)
        ld c,a
        ld a,(de)
        inc de
        or c
        ld (hl),a
        ret

; ---- local.wipe.frame, local.wipe.menu (CALL): every sprite off, then the displaced load. The same number of M1s always, so
; an interrupt inside keeps its own count in R: 212 up to the read, 1 in the original, 4 follow LD R,A -------------------
e_hide: push af
        push bc
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld b,MOST
.hh:    out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        out (ATTRP),a
        djnz .hh
        ld (V_OLD),a
        ld a,r
        ld c,a
        sub 86                  ; (211 + 4 - 1) mod 128
        xor c
        and 0x7F
        xor c
        ld r,a
        pop bc
        pop af
        ld de,HW_ATTR
        ret
rom_end:

; ---- start-up, called once by the stub -----------------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x15,0          ; sprites off while they are set up
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x43,0x20       ; sprite palette 1 for writes, auto-increment off
        ld hl,palette
        ld d,0
.c:     ld a,d
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc d
        ld a,d
        cp 112
        jr nz,.c
        nextreg 0x4B,0
        nextreg 0x1C,0x02       ; the clip window: the game's own view, x 32-223, y 16-159
        nextreg 0x19,32
        nextreg 0x19,223
        nextreg 0x19,16
.cw:    nextreg 0x19,159
        nextreg 0x15,0x01       ; sprites on, the higher number in front
        ret
; 7 figure types x 16 colours, RRRGGGBB: 0 clear, 1 the figure's fixed colour, 2 the lines' black, 3-15 the Spectrum's for painting
        MACRO TYPE body
        db 0,body,0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x03,0xE0,0x1C,0x1F,0xFC,0xFF
        ENDM
palette:
        TYPE 0xB6               ; the player: dark white
        TYPE 0xFC               ; his shot: bright yellow
        TYPE 0xE0               ; ghosts: bright red
        TYPE 0x1F               ; frightened ghosts: bright cyan
        TYPE 0x1C               ; the pill eater: bright green
        TYPE 0xE7               ; the pill dropper: bright magenta
        TYPE 0xFF               ; bursts and points: bright white
setup_end:

        SAVEBIN "mmg_rom.bin",CODE,rom_end-CODE
        SAVEBIN "mmg_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

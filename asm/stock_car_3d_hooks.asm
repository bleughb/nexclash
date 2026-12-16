; 3D Stock Car Championship (Firebird, 1988, 48K) - the four cars as hardware sprites laid over the
; game's own cars. The game reads the screen to find collisions (a car's image ANDed with the screen,
; 0xC750), so every pixel it draws stays; only the colouring of the cells under a car is removed, and
; a sprite in the car's colour covers the car's ink pixels. Stateless hooks in alt ROM image 1.
;
; Patch sites (original bytes checked by stock_car_3d.py):
;   0xC90D  3D C2 FD   DEC A / JP NZ,0xC8FD (0xC55A, draw all cars: the end of its last loop,
;                      which commits each car's move unless a collision refused it)  -> JP e_done
;   0xF9D0  26 5B 06   LD H,0x5B / LD B,.. (clear the screen; 0xF9CE falls into it)  -> JP e_cls
;   0xD27B  16 D6 D9   LD D,0xD6 / EXX (draw the track, at the start of a race)        -> JP e_track
; Screen-write patches (no hook): 0xC8AE, 0xC8B7, 0xC8BF, 0xC8CF, 0xC8D8, 0xC8E0  70 -> 00
;   (LD (HL),B: the car's colour into a cell).
; Car records: 0xD900 + 0x100 * n, n = 0..3; count at 0xF994. The car as DRAWN is at its accepted place:
; x = (IX+0x08), y = (IX+0x05), the top left pixel of its 16 x 8 image, and its image follows from its
; accepted heading (IX+0x0B), (IX+0x0A) by the game's own rule (0xC35D). The proposed values (IX+0x46),
; (IX+0x43), (IX+0x5F) are where it would go: after a collision the game draws it where it was, so a
; sprite set from those sat a pixel or two off the car in one draw in nine. (IX+0x5F) = 28 hides a car.
; Ink = (IX+0x3F).
; Sprites 0-3 = cars 0-3. A car's livery is picked by its ink (cyan, green, yellow, white = 0..3):
; pattern = 28 * livery + image (4 bits a pixel, 16 x 16, the game's 16 x 8 image in rows 4-11, so
; the sprite goes 4 lines above the image), palette offset = livery.
; Layer 2 (320 x 256, banks 16-20) is the backdrop: each circuit's own picture, read from the picture pack
; (the .nxb beside the patch) and unpacked when its track is drawn, on for the race, off at every screen clear;
; a circuit with no picture, or with Painted scenery off or no pack, has none. Only black
; PAPER is see-through (ULA palette 16 and 24 = the transparent colour); black ink stays solid. The
; game's own stands, trees and flags outside the track are covered: the picture's pixels over their
; cells use palette entries with the priority bit, which draw over the ULA. Screen memory is untouched.

        DEVICE ZXSPECTRUMNEXT

CARS    EQU 0xD900
NCARS   EQU 0xF994
IMAGES  EQU 28
L2BANK  EQU 16
PACK_PAGE EQU 26                ; bank 13's lower page: the picture pack's reader (nxb_run), its path and its state
BUF     EQU 42                  ; banks 21 to 24 (pages 42 to 49): a picture as read from the pack, 64K at most
MAXE    EQU 32                  ; entries a pack may hold
MENU    EQU 1                   ; the menu picture's key in the hooks (no track's data is there)

        ORG 0x386E
; ---- 0xC90D: the end of "draw all cars": every car is on the screen and its move settled. ----
; Interrupts are on; SP is the game's stack.
e_done: dec a
        jp nz,0xC8FD
        push af
        push bc
        push de
        push hl
        ld a,(NCARS)
        ld c,a                  ; C = cars in this race
        ld h,high CARS
        ld b,0                  ; B = car = sprite
.car:   ld a,b
        nextreg 0x34,a
        cp c
        jr nc,.hide
        ld l,0x5F
        ld a,(hl)
        cp IMAGES
        jr nc,.hide             ; the game's blank image: not shown
        ld l,0x0A
        ld e,(hl)
        inc l
        ld a,(hl)               ; A = heading, E = its fraction: the image, as 0xC35D works it out
        or a
        jr z,.round
        inc a
        cp 0x0C
        jr c,.image
        jr z,.round
        inc a
        cp 0x0E
        jr z,.round
        inc a
        cp 0x1A
        jr c,.image
.round: rl e
        adc a,0
.image:
        ld e,a                  ; E = image
        ld l,0x08
        ld a,(hl)
        add a,32
        nextreg 0x35,a          ; x, low 8 bits
        ld d,0
        rl d                    ; D = x bit 8
        ld l,0x05
        ld a,(hl)
        add a,28
        nextreg 0x36,a          ; y: the image is 4 rows down in its pattern
        ld l,0x3F
        ld a,(hl)
        and 7
        push hl
        ld hl,livery
        add hl,a
        ld a,(hl)               ; A = livery 0..3
        pop hl
        push af
        swapnib
        or d
        nextreg 0x37,a          ; palette offset = livery, x bit 8
        pop af
        push hl
        ld hl,first
        add hl,a
        ld a,(hl)
        pop hl
        add a,e
        ld e,a                  ; E = pattern = 28 * livery + image
        srl a
        or 0xC0
        nextreg 0x38,a          ; visible, attribute 4 used, pattern (upper bits)
        ld a,e
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a          ; 4-bit pattern, its lowest bit
        jr .next
.hide:  nextreg 0x38,0
.next:  inc h
        inc b
        ld a,b
        cp 4
        jr nz,.car
        ld a,(engines)
        or a
        call nz,sound
        pop hl
        pop de
        pop bc
        pop af
        ret                     ; the routine's own RET (0xC911)

; ---- An engine note for every car, on the Next's sound chips (the game itself only clicks the beeper,
; for car 1). Reads the cars' records, writes nothing the game can see. Cars 0-2 are channels A-C of
; chip 1, car 3 is channel A of chip 2; channel B of chip 2 is noise for a crash or a skid.
engines: db 1                   ; 0 = this option off (the build sets it)
sound:  ld bc,0x243B              ; the second chip on: the loader turns it off again after setup
        ld a,0x08
        out (c),a
        inc b
        in a,(c)
        or 0x02
        nextreg 0x08,a
        ld a,0xFF
        call chip
        ld a,7
        ld e,0x38               ; chip 1: three tones, no noise
        call ay
        ld h,high CARS
        ld d,0
.three: call note
        inc h
        inc d
        ld a,d
        cp 3
        jr nz,.three
        ld a,0xFE
        call chip
        ld a,7
        ld e,0x2E               ; chip 2: tone on A, noise on B
        call ay
        ld a,6
        ld e,0x0C
        call ay
        ld d,0
        call note
        ld h,high CARS          ; the loudest thing that is happening to any car in this race
        ld a,(NCARS)
        and 7
        ld e,0
        jr z,.none
        ld b,a
.bang:  ld l,0x10
        ld a,(hl)
        bit 6,a
        jr z,.skid
        ld e,15                 ; a crash
.skid:  rla
        jr nc,.nx
        ld l,0x01
        ld a,(hl)
        cp 0x30
        jr c,.nx
        ld a,e
        or a
        jr nz,.nx
        ld e,9                  ; tyres
.nx:    inc h
        djnz .bang
.none:  ld a,9
        jp ay                   ; chip 2, channel B: its volume

; H = the car's record, D = its channel on the chip selected: the note for its speed.
note:   ld a,h
        sub high CARS
        ld e,a
        ld a,(NCARS)
        dec a
        cp e
        ld e,0
        jr c,.vol               ; not in this race: silent
        ld l,0x01
        ld a,(hl)               ; its speed
        push af
        srl a
        srl a
        add a,a
        push hl
        ld hl,pitch
        add hl,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                  ; HL = tone period for that speed
        ld a,d
        add a,a
        add a,a
        add hl,a                ; each car a little apart, so four engines do not sound as one
        ex de,hl                ; E = low, D = high; H = channel
        ld a,h
        add a,a
        call ay
        ld e,d
        inc a
        call ay
        ld d,h
        pop hl
        pop af
        rlca
        rlca
        and 3
        add a,9                 ; louder as it goes faster: 9 to 12
        ld e,a
.vol:   ld a,d
        add a,8
; A = register, E = value, on the chip selected. Keeps A, D, E, H, L.
ay:     push bc
        ld bc,0xFFFD
        out (c),a
        ld b,0xBF
        out (c),e
        pop bc
        ret
; A = 0xFF chip 1, 0xFE chip 2 (both speakers).
chip:   push bc
        ld bc,0xFFFD
        out (c),a
        pop bc
        ret
quiet:  ld a,0xFF
        call .one
        ld a,0xFE
.one:   call chip
        ld e,0
        ld a,8
        call ay
        inc a
        call ay
        inc a
        jp ay
; Tone periods for speeds 0, 4, 8 ... 252: 110837 / (60 + 5.4 n) for n = 0..63, 60 Hz ticking over to 400 Hz flat out.
pitch:
        dw 1847,1695,1565,1455,1358,1274,1200,1133
        dw 1074,1021,972,928,888,851,817,786
        dw 757,730,705,682,660,639,620,602
        dw 585,568,553,539,525,512,499,487
        dw 476,465,455,445,436,427,418,410
        dw 402,394,386,379,372,366,359,353
        dw 347,341,336,330,325,320,315,310
        dw 306,301,297,293,289,285,281,277
livery: db 0,0,0,0,1,0,2,3      ; by ink: green 4, cyan 5, yellow 6, white 7
first:  db 0,IMAGES,2*IMAGES,3*IMAGES

; ---- 0xF9D0: clear the screen (A = attribute). No cars are on it afterwards. ----
; The game clears it here before drawing a track (called from 0xBEDE, so it returns to 0xBEE1), and from
; 0xF9CE for its text screens: the menu, the instructions, the final positions. A text screen gets the
; menu's picture behind it, in a build with Painted scenery on (the track hook is in place at 0xD27B).
; Every register is handed on as the game's own two instructions would leave it.
e_cls:  push af
        push bc
        push de
        push hl
        call quiet              ; no engines on a menu or a results screen
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 4
        jr nz,.h
        ld a,(0xD27B)
        cp 0xC3
        jr nz,.off              ; a build without pictures
        ld hl,8
        add hl,sp               ; the return address, above the four saved pairs
        ld a,(hl)
        cp 0xE1
        jr nz,.text
        inc hl
        ld a,(hl)
        cp 0xBE
        jr nz,.text
.off:   nextreg 0x69,0          ; a track is about to be drawn: Layer 2 off until its picture is ready
        jr .go
.text:  ld de,MENU
        call show
.go:    pop hl
        pop de
        pop bc
        pop af
        ld h,0x5B
        ld b,0x18
        jp 0xF9D4

; ---- 0xD27B: draw the track. A race is on the screen from here until the next clear. ----
e_track:
        push af
        push bc
        push de
        push hl
        ld de,(0xD4B9)          ; DE = this circuit's track data
        call show
        pop hl
        pop de
        pop bc
        pop af
        ld d,0xD6
        exx
        jp 0xD27E

; Show the picture for DE (a circuit's track data address as at 0xD4B9, or MENU) from the picture pack: the
; reader is in RAM, the pack page (nxb_run), as the card's calls need it. The game's stack may be in slot 7,
; where the pack page goes, so the call is made on a stack of the pack page's own; the game's SP is kept there.
; Keeps every register but AF; slot 7 back to the game's page.
show:   nextreg 0x57,PACK_PAGE
        ld (pk_gsp),sp
        ld sp,pk_tstack
        call nxb_run
        ld sp,(pk_gsp)
        nextreg 0x57,1
        ret
rom_end:

; --- setup routine (stub bank, 0xD000). Bank 11 holds the patterns (112 x 128 bytes), then at
;     0x3800 the sprite palette (64 colours, 2 bytes each).
        ORG 0xD000
setup:  nextreg 0x57,22             ; bank 11, lower page at 0xE000
        ld bc,0x303B
        xor a
        out (c),a
        ld hl,0xE000
        ld d,32                     ; the first 8K of patterns
        call upload
        nextreg 0x57,23             ; bank 11, upper page
        ld hl,0xE000
        ld d,24                     ; the other 6K
        call upload
        nextreg 0x43,0x20           ; sprite palette 0
        nextreg 0x40,0
        ld hl,0xF800
        ld b,128
.sp:    ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .sp
        nextreg 0x43,0x00           ; ULA palette 0: black paper, plain and bright, is the see-through colour
        nextreg 0x40,16
        nextreg 0x41,0xE3
        nextreg 0x40,24
        nextreg 0x41,0xE3
        nextreg 0x57,21
        nextreg 0x14,0xE3           ; the see-through colour
        nextreg 0x4A,0              ; and what shows where nothing is drawn: black
        nextreg 0x4B,0              ; sprite transparency index 0
        nextreg 0x12,L2BANK
        nextreg 0x70,0x10           ; Layer 2 320 x 256, 256 colours
        nextreg 0x1C,1              ; its clip window: all of it
        nextreg 0x18,0
        nextreg 0x18,159
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x16,0              ; no scroll
        nextreg 0x17,0
        nextreg 0x71,0
        nextreg 0x69,0              ; Layer 2 off until a race
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x09           ; sprites on; sprites over the ULA over Layer 2
        ld bc,0x243B                ; the sound chips in both speakers (the engine hook does the rest)
        ld a,0x09
        out (c),a
        inc b
        in a,(c)
        or 0xE0
        nextreg 0x09,a
        nextreg 0x57,PACK_PAGE      ; the game starts on its menu, with no clear: its picture from the pack now,
        ld de,MENU                  ; if Painted scenery is on and the loader found the pack (nxb_run keeps the
        call nxb_run                ; stub's slot 6 and stack: it runs on its own)
        nextreg 0x57,21
        ret
upload: ld bc,0x005B
        otir
        dec d
        jr nz,upload
        ret
setup_end:


; ---- The picture pack reader: the pack page (bank 13's lower page, PACK_PAGE), at slot 7 while it runs. ----
; Painted scenery's pictures are not in the .nex: they are in the .nxb beside the patch, read by the shared reader
; (lib/nxb_reader.asm, docs/formats/NXB.md), whose path the loader writes into nxb_path (INF1 pack_path=13:1024) when
; the option is on and the pack passed its menu check. An entry is one circuit's picture (kind 0, its number) or the
; menu's (kind 1, number 0), in codec nxc.layer2-320x256-zx0@1 (lib/nxb_l2zx0.asm). Each picture is read whole into
; the buffer (banks 21-24, memory every Next has), its CRC-32 checked the first time it is read this session, and
; unpacked into Layer 2. Any failure: no picture for it (Layer 2 off, the game's own scenery), and the game plays on.
        ORG 0xE000
NXB_MAXE  EQU MAXE
NXB_BUF   EQU BUF
NXB_STACK EQU pk_stack
NXB_L2BANK EQU L2BANK
        INCLUDE "lib/nxb_reader.asm"
        INCLUDE "lib/nxb_l2zx0.asm"
pk_tracks: ds 2*MAXE            ; circuit n's track data address (as at 0xD4B9) at 2 * (n - 1), 0 after the last: the build
pk_on:   db 0                   ; 1: Painted scenery on (the option's build sets it)
pk_held: dw 0                   ; the picture Layer 2 holds (the hook's key: a track data address, or MENU); 0 none
pk_gsp:  dw 0                   ; show: the game's SP
pk_hkey: dw 0                   ; the hook's key being shown

; nxb_job (the reader's nxb_run calls it): DE = the hook's key (a circuit's track data address, or MENU). Shows that
; picture in Layer 2 and turns Layer 2 on when the pack has it and it reads and passes; otherwise Layer 2 off.
nxb_job:
        call pk_go
        ld a,0x80               ; NC: Layer 2 holds the picture: on
        jr nc,.l2
        xor a                   ; no picture: off, the game's own scenery
.l2:    nextreg 0x69,a
        ret

; pk_go: DE = the hook's key. NC: Layer 2 holds its picture; carry: no picture for it.
pk_go:  ld a,(pk_on)
        or a
        scf
        ret z                   ; Painted scenery off
        call nxb_avail
        ret c                   ; no pack, or it failed its checks this session
        ld (pk_hkey),de
        ld hl,(pk_held)
        or a
        sbc hl,de
        ret z                   ; Layer 2 holds it already (NC)
        ld hl,1                 ; MENU: kind 1, number 0
        ld bc,0
        ld a,d
        or a
        jr nz,.track
        ld a,e
        cp MENU
        jr z,.key
.track: ld hl,0                 ; a circuit: kind 0, its number
        ld ix,pk_tracks
        ld bc,1
.t:     ld a,(ix+0)
        or (ix+1)
        scf
        ret z                   ; a track this pack does not name: no picture
        ld a,(ix+0)
        cp e
        jr nz,.tn
        ld a,(ix+1)
        cp d
        jr z,.key
.tn:    inc ix
        inc ix
        inc bc
        jr .t
.key:   call nxb_find           ; the pack opened and checked at first need, the entry looked up
        ret c
        ld de,NXB_L2HEAD
        call nxb_load           ; read whole, its CRC checked once this session
        ret c
        call nxb_l2_check
        jp c,nxb_fail           ; its streams do not fit the codec: never read again this session
        ld hl,0
        ld (pk_held),hl         ; Layer 2 holds no picture until this one is in
        call nxb_l2_show
        ld hl,(pk_hkey)
        ld (pk_held),hl
        or a
        ret
pk_code_end:
        ASSERT pk_code_end <= pk_tstack - 16
pk_tstack EQU 0xFF00            ; show's stack: below nxb_run's own, which runs from the top of the page
pk_stack EQU 0x0000

        SAVEBIN "sc_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "sc_setup.bin",0xD000,setup_end-0xD000
        SAVEBIN "sc_pack.bin",0xE000,pk_code_end-0xE000

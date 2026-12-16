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
PACK_PAGE EQU 26                ; bank 13's lower page: the picture pack's reader (pk_show), its path and its state
BUF     EQU 42                  ; banks 21 to 24 (pages 42 to 49): a picture as read from the pack, 64K at most
MAXE    EQU 32                  ; entries a pack may hold
HEADER  EQU 512                 ; a pack's header
L2HEAD  EQU 532                 ; an entry's palette and streams' lengths, before its streams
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
; reader is in RAM, the pack page (pk_show), as the card's calls need it. The game's stack may be in slot 7,
; where the pack page goes, so the call is made on a stack of the pack page's own; the game's SP is kept there.
; Keeps every register but AF; slot 7 back to the game's page.
show:   nextreg 0x57,PACK_PAGE
        ld (pk_gsp),sp
        ld sp,pk_tstack
        call pk_show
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
        ld de,MENU                  ; if Painted scenery is on and the loader found the pack (pk_show keeps the
        call pk_show                ; stub's slot 6 and stack: it runs on its own)
        nextreg 0x57,21
        ret
upload: ld bc,0x005B
        otir
        dec d
        jr nz,upload
        ret
setup_end:


; ---- The picture pack reader: the pack page (bank 13's lower page, PACK_PAGE), at slot 7 while it runs. ----
; Painted scenery's pictures are not in the .nex: they are in the .nxb beside the patch (docs/formats/NXB.md),
; whose path the loader writes into pk_path when the option is on and the pack passed its menu check. An entry is
; one circuit's picture (kind 0, its number) or the menu's (kind 1, number 0), in codec nxc.layer2-320x256-zx0@1:
; the palette (512 bytes), the ten streams' lengths (2 bytes each), then ten ZX0 streams, one for each 8K of Layer 2.
; At first need the pack is opened (read only) and its header and table read and checked once: header CRC, the
; table's CRC, keys ascending, entries in place. Each picture is then found by a binary search of the table, read
; whole into BUF (banks 21-24, memory every Next has), its CRC-32 checked the first time it is read this session,
; and unpacked into Layer 2. Any failure: no picture for it (Layer 2 off, the game's own scenery), and the game plays
; on; a pack that fails its checks gives none this session. The card is reached through NextZXOS's esxDOS API (RST 8)
; as the card test did: the DivMMC automap on only around each call, the 48K ROM in slots 0 and 1 (the alternate
; ROM off), interrupts off; the code, its stack, the path and every buffer above 0x4000.
        ORG 0xE000
pk_crc:  ds 1024                ; CRC-32, a table for each of its four bytes (0xE000, 0xE100, ...): the build writes it
pk_path: ds 256                 ; the pack's path, ending in 0: the loader writes it (INF1 pack_path=13:1024). 0: none
pk_head: ds 512                 ; the pack's header, as read
pk_table: ds 16*MAXE            ; its table, as read: key, offset, length, CRC-32, 4 bytes each
pk_tracks: ds 2*MAXE            ; circuit n's track data address (as at 0xD4B9) at 2 * (n - 1), 0 after the last: the build
pk_on:   db 0                   ; 1: Painted scenery on (the option's build sets it)
pk_state: db 0                  ; 0: the pack not opened yet; 1: open and checked; 2: no pictures this session
pk_handle: db 0
pk_held: dw 0                   ; the picture Layer 2 holds (the hook's key: a track data address, or MENU); 0 none
pk_pass: ds MAXE/8              ; a bit an entry: its CRC passed this session
pk_bad:  ds MAXE/8              ; a bit an entry: it failed, it is not read again
pk_gsp:  dw 0                   ; show: the game's SP
pk_sp:   dw 0                   ; pk_show: its caller's SP
pk_m4:   db 0                   ; slots 4, 5, 6 as pk_show found them
pk_m5:   db 0
pk_m6:   db 0
pk_0a:   db 0                   ; NR 0x0A, 0x8C, 0x50, 0x51 as a card call found them
pk_8c:   db 0
pk_50:   db 0
pk_51:   db 0
pk_hkey: dw 0                   ; the hook's key being shown
pk_key:  ds 4                   ; its key in the pack
pk_idx:  db 0                   ; its place in the table
pk_mask: db 0                   ; its bit in pk_pass and pk_bad
pk_boff: dw 0                   ; and that bit's byte
pk_ent:  ds 16                  ; its table entry
pk_end:  ds 4                   ; the table check: where the entry before ends
pk_crcv: ds 4                   ; a CRC-32 being worked out
pk_lens: ds 20                  ; the ten streams' lengths
pk_at:   dw 0                   ; the next stream's place in the entry
pk_pg:   db 0                   ; the buffer page at slot 6
pk_magic: db "NXBP",1           ; magic and version_major

; pk_show: DE = the hook's key (a circuit's track data address, or MENU). Its caller has this page at slot 7 and
; its stack anywhere (in slot 6 too: the setup's): this runs on its own stack at the top of this page. Shows that
; picture in Layer 2 and turns Layer 2 on when the pack has it and it reads and passes; otherwise Layer 2 off.
; Every register kept, the alternate set and IX, IY too; interrupts as they were; slots 4 to 6, the CPU speed, the
; DivMMC automap, the alternate ROM and slots 0 and 1 as they were.
pk_show:
        ld (pk_sp),sp
        ld sp,pk_stack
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
        call nrd
        and 3
        ld (.speed + 3),a       ; the speed the game runs at, put back at the end
        nextreg 0x07,3          ; 28 MHz for the reads, the check and the unpacking
        ld a,0x54
        call nrd
        ld (pk_m4),a
        ld a,0x55
        call nrd
        ld (pk_m5),a
        ld a,0x56
        call nrd
        ld (pk_m6),a
        pop de
        call pk_go
        ld a,0x80               ; NC: Layer 2 holds the picture: on
        jr nc,.l2
        xor a                   ; no picture: off, the game's own scenery
.l2:    nextreg 0x69,a
        ld a,(pk_m4)
        nextreg 0x54,a
        ld a,(pk_m5)
        nextreg 0x55,a
        ld a,(pk_m6)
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
        ld sp,(pk_sp)
.eiop:  nop
        ret

; pk_go: DE = the hook's key. NC: Layer 2 holds its picture; carry: no picture for it.
pk_go:  ld a,(pk_on)
        or a
        scf
        ret z                   ; Painted scenery off
        ld a,(pk_path)
        or a
        scf
        ret z                   ; no pack: the loader found none, or an older loader that writes no path
        ld a,(pk_state)
        cp 2
        scf
        ret z                   ; the pack failed its checks this session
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
.key:   ld (pk_key),bc
        ld (pk_key+2),hl
        ld a,(pk_state)
        or a
        call z,pk_open          ; first need: the pack opened, its header and table read and checked
        ld a,(pk_state)
        dec a
        scf
        ret nz
        call pk_search          ; IX = its entry, A = its place
        ret c                   ; not in the pack: no picture
        call bitof
        ld hl,pk_bad
        add hl,de
        and (hl)
        scf
        ret nz                  ; it failed before: not read again
        push ix
        pop hl
        ld de,pk_ent
        ld bc,16
        ldir
        ld hl,(pk_ent+10)
        ld a,h
        or l
        jr nz,.bad              ; 64K or more: more than the buffer holds
        ld hl,(pk_ent+8)
        ld de,L2HEAD
        or a
        sbc hl,de
        jr c,.bad               ; shorter than its palette and lengths
        call pk_read
        jr c,.bad
        ld de,(pk_boff)
        ld hl,pk_pass
        add hl,de
        ld a,(pk_mask)
        and (hl)
        jr nz,.ok               ; its CRC passed before this session
        call pk_check
        jr c,.bad
        ld de,(pk_boff)
        ld hl,pk_pass
        add hl,de
        ld a,(pk_mask)
        or (hl)
        ld (hl),a
.ok:    call pk_unpack
        ret nc
.bad:   ld de,(pk_boff)
        ld hl,pk_bad
        add hl,de
        ld a,(pk_mask)
        or (hl)
        ld (hl),a
        scf
        ret

; bitof: A = an entry's place -> A = (pk_mask) its bit, DE = (pk_boff) the bit's byte.
bitof:  ld c,a
        srl a
        srl a
        srl a
        ld e,a
        ld d,0
        ld (pk_boff),de
        ld a,c
        and 7
        ld b,a
        inc b
        ld a,0x80
.s:     rlca
        djnz .s
        ld (pk_mask),a
        ret

; pk_open: F_OPEN the path, read only; the header (512 bytes) and the table read and checked. pk_state 1 if they
; pass, 2 if not (no pictures this session).
pk_open:
        ld a,2
        ld (pk_state),a
        ld ix,pk_path
        ld a,'*'                ; the current drive, unless the path names one
        ld b,0x01               ; read; the file must be there
        call esx_pre
        rst 8
        db 0x9A                 ; F_OPEN: A = drive, IX = name, B = mode -> A = handle
        call esx_post
        ret c                   ; no such file, or the card's error
        ld (pk_handle),a
        ld ix,pk_head
        ld bc,512
        call pk_fread
        jp c,.close
        ld hl,pk_head
        ld de,pk_magic
        ld b,5
.m:     ld a,(de)
        cp (hl)
        jp nz,.close
        inc hl
        inc de
        djnz .m
        ld hl,(pk_head+6)
        ld de,HEADER
        or a
        sbc hl,de
        jp nz,.close            ; header_size
        ld hl,(pk_head+14)
        ld de,16
        sbc hl,de
        jp nz,.close            ; entry_size
        ld hl,(pk_head+12)
        ld a,h
        or a
        jp nz,.close
        ld a,l
        or a
        jp z,.close
        cp MAXE+1
        jp nc,.close            ; entry_count: 1 to MAXE
        call crc_init
        ld hl,pk_head
        ld bc,508
        call crc_run
        ld de,pk_head+508
        call crc_cmp
        jp c,.close             ; header_crc
        ld hl,(pk_head+12)
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        push hl
        ld b,h
        ld c,l
        ld ix,pk_table
        call pk_fread           ; the table follows the header
        pop bc
        jp c,.close
        push bc
        call crc_init
        ld hl,pk_table
        call crc_run
        ld de,pk_head+16
        call crc_cmp
        pop hl                  ; 16 x entry_count
        jp c,.close             ; table_crc
        ld de,HEADER
        add hl,de
        ld (pk_end),hl          ; the first entry starts at or after the table's end
        ld hl,0
        ld (pk_end+2),hl
        ld ix,pk_table
        ld a,(pk_head+12)
        ld b,a
.e:     push bc
        ld a,(pk_head+12)
        cp b
        jr z,.first
        push ix
        pop de                  ; this key
        ld hl,-16
        add hl,de               ; the one before
        call cmp32
        jp nc,.out              ; keys strictly ascending
.first: push ix
        pop hl
        ld de,4
        add hl,de               ; its offset
        ld de,pk_end
        call cmp32
        jp c,.out               ; before the end of the one before
        ld a,(ix+8)
        or (ix+9)
        or (ix+10)
        or (ix+11)
        jp z,.out               ; length 0
        ld l,(ix+4)             ; pk_end = offset + length
        ld h,(ix+5)
        ld e,(ix+8)
        ld d,(ix+9)
        add hl,de
        ld (pk_end),hl
        ld l,(ix+6)
        ld h,(ix+7)
        ld e,(ix+10)
        ld d,(ix+11)
        adc hl,de
        ld (pk_end+2),hl
        jp c,.out
        ld hl,pk_head+8         ; file_length
        ld de,pk_end
        call cmp32
        jp c,.out               ; it ends past the file
        ld de,16
        add ix,de
        pop bc
        djnz .e
        ld a,1
        ld (pk_state),a
        ret
.out:   pop bc
.close: ld a,(pk_handle)
        call esx_pre
        rst 8
        db 0x9B                 ; F_CLOSE
        call esx_post
        ret

; pk_fread: BC bytes from the pack where it stands to IX (above 0x4000). Carry: the card's error, or fewer bytes.
pk_fread:
        push bc
        ld a,(pk_handle)
        call esx_pre
        rst 8
        db 0x9D                 ; F_READ: A = handle, IX = where, BC = bytes -> BC = bytes read
        call esx_post
        pop hl
        ret c
        or a
        sbc hl,bc
        ret z
        scf
        ret

; pk_search: pk_key in the table (a binary search) -> IX = its entry, A = its place. Carry: not in the pack.
pk_search:
        ld a,(pk_head+12)
        ld b,a                  ; above the last place it can be
        ld c,0                  ; the first place it can be
.l:     ld a,c
        cp b
        ccf
        ret c                   ; none left: not there
        add a,b
        rra
        ld (pk_idx),a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,pk_table
        add hl,de
        push hl
        pop ix
        ld de,pk_key
        push bc
        call cmp32
        pop bc
        jr z,.f
        ld a,(pk_idx)
        jr c,.up
        ld b,a                  ; it is before this one
        jr .l
.up:    inc a
        ld c,a                  ; it is after this one
        jr .l
.f:     ld a,(pk_idx)
        or a
        ret

; cmp32: the 4-byte numbers at HL and DE (least significant first). Carry: (HL) < (DE); Z: equal. Keeps HL, DE.
cmp32:  push hl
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

; pk_read: the entry pk_ent names into the buffer, from page BUF on, 8K at a time through slot 6. Carry: not read.
pk_read:
        ld de,(pk_ent+4)
        ld bc,(pk_ent+6)        ; BCDE = its offset
        ld a,(pk_handle)
        ld ix,0                 ; IXL = 0: from the start of the file
        call esx_pre
        rst 8
        db 0x9F                 ; F_SEEK
        call esx_post
        ret c
        ld hl,(pk_ent+8)        ; HL = bytes left
        ld a,BUF
.p:     ld (pk_pg),a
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
        call pk_fread
        pop de
        pop hl
        ret c
        or a
        sbc hl,de
        ret z                   ; all of it (NC)
        ld a,(pk_pg)
        inc a
        jr .p

; pk_check: the CRC-32 of the entry in the buffer, against its table's. Carry: it differs.
pk_check:
        call crc_init
        ld hl,(pk_ent+8)
        ld a,BUF
.p:     ld (pk_pg),a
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
        call crc_run
        pop de
        pop hl
        or a
        sbc hl,de
        jr z,.done
        ld a,(pk_pg)
        inc a
        jr .p
.done:  ld de,pk_ent+12
; crc_cmp: the CRC-32 worked out, against the 4 bytes at DE. Carry: they differ.
crc_cmp:
        ld hl,pk_crcv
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
crc_init:
        ld hl,0xFFFF
        ld (pk_crcv),hl
        ld (pk_crcv+2),hl
        ret
; crc_run: BC bytes (1 or more) at HL into the CRC-32 being worked out (pk_crcv): a table look-up a byte, 113 T-states.
; Uses the alternate set (pk_show keeps the game's).
crc_run:
        ld a,c
        ld c,b
        ld b,a                  ; B = the count's low byte, C = its high byte, 1 more if the low byte is not 0
        or a
        jr z,.z
        inc c
.z:     exx
        ld de,(pk_crcv)         ; E, D, C, B: the CRC's four bytes, the lowest first
        ld bc,(pk_crcv+2)
        exx
.lp:    ld a,(hl)
        inc hl
        exx
        xor e
        ld l,a
        ld h,high pk_crc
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
        ld (pk_crcv),de
        ld (pk_crcv+2),bc
        exx
        ret

; pk_unpack: the entry in the buffer into Layer 2. Its streams' lengths checked first (each 1 or more, ending within
; the two pages a stream is read through, adding up to the entry): carry, and Layer 2 untouched, if they do not.
; Then Layer 2 off, its palette, the ten streams (slot 4 = Layer 2's page, slots 5 and 6 = the stream's two pages).
pk_unpack:
        nextreg 0x55,BUF
        nextreg 0x56,BUF+1
        ld hl,0xA200
        ld de,pk_lens
        ld bc,20
        ldir
        ld hl,L2HEAD
        ld ix,pk_lens
        ld b,10
.v:     ld e,(ix+0)
        ld d,(ix+1)
        ld a,d
        or e
        scf
        ret z                   ; an empty stream
        push hl
        ld a,h
        and 0x1F
        ld h,a
        add hl,de
        jp c,.no
        push bc
        ld bc,0x4001
        or a
        sbc hl,bc
        pop bc
        jp nc,.no               ; past the second page
        pop hl
        add hl,de
        ccf
        ret nc                  ; (carry: past 64K)
        inc ix
        inc ix
        djnz .v
        ld de,(pk_ent+8)
        or a
        sbc hl,de
        scf
        ret nz                  ; they do not add up to the entry
        ld hl,0
        ld (pk_held),hl         ; Layer 2 holds no picture until this one is in
        nextreg 0x69,0          ; off while it is unpacked
        nextreg 0x43,0x10       ; its palette: 256 colours, two bytes each
        nextreg 0x40,0
        ld hl,0xA000
        ld b,0
.pa:    ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .pa
.pb:    ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .pb
        ld hl,L2HEAD
        ld (pk_at),hl
        ld ix,pk_lens
        ld a,2*L2BANK           ; the ten pages of Layer 2
.s:     push af
        nextreg 0x54,a
        ld hl,(pk_at)
        ld a,h
        rlca
        rlca
        rlca
        and 7
        add a,BUF
        nextreg 0x55,a          ; the stream's page and the next
        inc a
        nextreg 0x56,a
        ld a,h
        and 0x1F
        or 0xA0
        ld h,a
        ld de,0x8000
        call dzx0
        ld hl,(pk_at)
        ld e,(ix+0)
        ld d,(ix+1)
        add hl,de
        ld (pk_at),hl
        inc ix
        inc ix
        pop af
        inc a
        cp 2*L2BANK+10
        jr nz,.s
        ld hl,(pk_hkey)
        ld (pk_held),hl
        or a
        ret
.no:    pop hl
        scf
        ret

; esx_pre, esx_post: around each RST 8. The DivMMC automap on, the alternate ROM off and the 48K ROM in slots 0 and 1,
; then each put back as it was. Keep AF, BC, DE, HL and IX.
esx_pre:
        push af
        push bc
        ld a,0x0A
        call nrd
        ld (pk_0a),a
        or 0x10
        nextreg 0x0A,a          ; automap on: RST 8 maps the card's ROM and RAM in
        ld a,0x8C
        call nrd
        ld (pk_8c),a
        ld a,0x50
        call nrd
        ld (pk_50),a
        ld a,0x51
        call nrd
        ld (pk_51),a
        nextreg 0x8C,0          ; the alternate ROM off: the 48K ROM itself, as the API wants it
        nextreg 0x50,0xFF
        nextreg 0x51,0xFF
        pop bc
        pop af
        ret
esx_post:
        push af
        push bc
        ld a,(pk_0a)
        nextreg 0x0A,a          ; automap off again
        ld a,(pk_8c)
        nextreg 0x8C,a
        ld a,(pk_50)
        nextreg 0x50,a
        ld a,(pk_51)
        nextreg 0x51,a
        pop bc
        pop af
        ret
; nrd: A = a Next register -> A = its value. BC lost.
nrd:    ld bc,0x243B
        out (c),a
        inc b
        in a,(c)
        ret

; ZX0 "standard" decoder, v2 format, by Einar Saukas and Urusergi (BSD-3-Clause,
; https://github.com/einar-saukas/ZX0). HL = packed data, DE = where to unpack it.
dzx0:   ld bc,0xFFFF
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
.new:   pop bc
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
pk_code_end:
        ASSERT pk_code_end <= pk_tstack - 16
pk_tstack EQU 0xFF00            ; show's stack: below pk_show's own, which runs from the top of the page
pk_stack EQU 0x0000

        SAVEBIN "sc_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "sc_setup.bin",0xD000,setup_end-0xD000
        SAVEBIN "sc_pack.bin",0xE000,pk_code_end-0xE000

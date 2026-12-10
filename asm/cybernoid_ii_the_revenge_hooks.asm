; Cybernoid II: The Revenge (Hewson, 1988, 128K) - figures become hardware sprites.
;
; The game XORs its figures onto the screen with three plotters (small 16 x 8, big 24 x 16, tile 16 x 16) and one shot
; plot, and afterwards paints the figure's attribute cells with a colour of its own (where the room map is empty).
; Here every plot still runs as the game wrote it, so the ULA bitmap is unchanged and the game may read it. The hooks
; add a sprite over each figure: a plot toggles an image (image, y, x) in a table of 128 entries, as XOR does. An image
; taken off stays showing until the next tick or until a new image reuses its entry, so a figure that moves by erase and
; draw never leaves a gap. The paints are removed (no game logic reads them), so a figure has ONE colour per type:
; small, big, tile, shot (the sprite palette, set in setup).
;
; Entries 0-23 (big and tile): sprites 2i and 2i+1 and the 256-byte pattern slot i, uploaded when the entry takes a
; new image. Entries 24-103 (small and shot): sprite i+24 on a resident pattern. Entries 104-127: small images past
; the 128 sprites, kept so the XOR count stays right, not shown.
;
; Code in the alt ROM image, state page at slot 6 while a hook runs (neither the plotters nor the interrupt handler
; touch slot 6, but the plotters read their graphics from it: the page goes back before the original plot runs).
; Hooks run at 28 MHz; the handler runs at the game's own clock. Interrupts stay on.
        DEVICE ZXSPECTRUMNEXT

STATE   EQU 22                  ; the state page (8K, at slot 6 while a hook runs)
PAT_S   EQU 26                  ; 64 small images, 128 bytes each (resident in pattern slots 24-55)
PAT_P   EQU 27                  ; the shot, 128 bytes (resident in pattern slot 56)
PAT_B   EQU 28                  ; 72 big images, 256 bytes each, 32 to a page (28-30)
PAT_T   EQU 31                  ; 254 tile images, 128 bytes each, 64 to a page (31-34)

IDB     EQU 64                  ; image ids: small 0-63, big IDB.., tile IDT.., the shot IDP
IDT     EQU 136
IDP     EQU 390
NTILE   EQU 254                 ; tile images the graphics table holds before the small graphics

ST      EQU HW_SCREEN+0x8000  ; not-address: size, mask or offset
EX      EQU ST+0x000
EY      EQU ST+0x100
GL      EQU ST+0x200
GH      EQU ST+0x300; not-address: size, mask or offset
ES      EQU ST+0x400            ; 0 free, 1 taken off but still showing, 2 on
VG      EQU ST+0x700            ; word: the image id being toggled
VK      EQU ST+0x702            ; its kind: 1 small, 2 big, 3 tile, 4 shot
VE      EQU ST+0x703            ; the entry
OVF     EQU ST+0x704            ; counts images that found no entry (the verifier fails on it)
V_ACTIVE EQU ST+0x710           ; 1 while a hook runs at 28 MHz
V_SPEED EQU ST+0x711            ; the game's clock to go back to
IRQ_MAP EQU ST+0x712            ; the interrupt handler's saved slot 6 page, register selection and clock
IRQ_SEL EQU ST+0x713
IRQ_SPEED EQU ST+0x714
BL      EQU ST+0x800            ; one byte per image id: 1 = the image draws nothing
T48     EQU ST+0xA00            ; (graphic offset / 16) of a big image -> its number, 255 = not an image

        ORG 0x2800

; ---- small plotter: A frame (mod 16), E x, D y ----
e_s:    push af
        push bc
        push de
        push hl
        call enter
        and 15
        add a,a
        add a,a
        ld c,a
        ld a,e
        and 3
        or c
        ld l,a
        ld h,0                  ; the image number 0-63
        ld a,e
        and 0x7F
        ld e,a
        ld a,1
        call setid
        call z,tog
        call leave
        pop hl
        pop de
        pop bc
        pop af
        push af
        push bc
        push de
        jp SITE_PLOTTER_ENTRY+3

; ---- the shot: one byte of 0xBD on a line, at column (E and 0x7C) / 4 ----
e_p:    push af
        push bc
        push hl
        push de
        call enter
        ld a,e
        and 0x7C
        ld e,a
        ld hl,IDP
        ld a,4
        call setid
        call z,tog
        call leave
        pop de
        pop hl
        pop bc
        pop af
        push af
        push bc
        push hl
        jp SITE_LOCAL_PLOT_SHOT+3

; ---- big plotter: A frame, DE new y/x, BC old y/x, HL old graphic ----
e_b:    push af
        push bc
        push de
        push hl
        call enter
        push af
        push de
        ld d,b
        ld e,c
        ld b,h
        ld c,l
        call a2id
        call z,tog
        pop de
        pop af
        cp 18                   ; the graphics table holds 18 frames
        jr nc,.out
        add a,a
        add a,a
        ld c,a
        ld a,e
        and 3
        or c
        ld l,a
        ld h,0
        ld bc,IDB
        add hl,bc
        ld a,2
        call setid
        call z,tog
.out:   call leave
        pop hl
        pop de
        pop bc
        pop af
        push af
        push bc
        push de
        jp SITE_LOCAL_PLOT_BIG+3

; ---- tile plotter, figure callers only (their CALL operand points here): same arguments ----
e_t:    push af
        push bc
        push de
        push hl
        call enter
        push af
        push de
        ld d,b
        ld a,c
        and 0x7F
        ld e,a
        ld b,h
        ld c,l
        call a2id
        call z,tog
        pop de
        pop af
        cp NTILE
        jr nc,.out
        ld l,a
        ld h,0
        ld bc,IDT
        add hl,bc
        ld a,e
        and 0x7F
        ld e,a
        ld a,3
        call setid
        call z,tog
.out:   call leave
        pop hl
        pop de
        pop bc
        pop af
        jp SITE_LOCAL_PLOT_TILE

; ---- a tick begins: images taken off and not reused go ----
e_tick: push af
        push bc
        push hl
        call enter
        ld hl,ES
        ld bc,128
.f:     ld a,1
        cpir
        jr nz,.d
        dec hl
        ld (hl),0
        ld a,l
        call hide
        inc hl
        ld a,b
        or c
        jr nz,.f
.d:     call leave
        pop hl
        pop bc
        pop af
        xor a
        ld (SITE_LOCAL_FRAME_COUNTER),a
        jp SITE_LOCAL_TICK+4

; ---- the two screen clears: every sprite off ----
e_c1:   call clear
        ld c,0
        ld hl,HW_ATTR+0x2FF            ; not-address: last attribute cell offset
        jp SITE_LOCAL_CLEAR1+5
e_c2:   call clear
        ld c,0
        ld hl,HW_ATTR+0x80
        jp SITE_LOCAL_CLEAR2+5

clear:  push af
        push bc
        push hl
        call enter
        ld hl,ES
        ld b,128
.l:     ld a,(hl)
        or a
        jr z,.n
        ld (hl),0
        ld a,l
        call hide
.n:     inc l
        djnz .l
        call leave
        pop hl
        pop bc
        pop af
        ret

; ---- hook entry and exit: state page in, 28 MHz; the game's clock and slot 6 back ----
enter:  nextreg 0x56,STATE
        push af
        push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,HW_NR_TURBO
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (V_SPEED),a
        ld a,1
        ld (V_ACTIVE),a
        nextreg 7,3
        pop bc
        pop af
        ret
leave:  push af
        ld a,(V_SPEED)
        nextreg 7,a
        xor a
        ld (V_ACTIVE),a
        nextreg 0x56,0
        pop af
        ret

; ---- the interrupt handler runs at the clock of the game it interrupted, with its own register selection ----
irq_in: push af
        push bc
        push de
        push hl
        ld bc,HW_PORT_NEXT_REG_SELECT
        in a,(c)
        ld d,a                  ; the selected register
        ld a,0x56
        out (c),a
        inc b
        in a,(c)
        ld e,a                  ; slot 6's page
        nextreg 0x56,STATE
        ld a,d
        ld (IRQ_SEL),a
        ld a,e
        ld (IRQ_MAP),a
        dec b
        ld a,HW_NR_TURBO
        out (c),a
        inc b
        in a,(c)
        and 3
        ld (IRQ_SPEED),a
        ld a,(V_ACTIVE)
        or a
        ld a,(IRQ_SPEED)
        jr z,.go
        ld a,(V_SPEED)
.go:    nextreg 7,a
        pop hl
        pop de
        pop bc
        pop af
        push af
        push bc
        push de
        jp SITE_IRQ_HANDLER+3
irq_out: push af
        push bc
        push hl
        ld a,(IRQ_SPEED)
        nextreg 7,a
        ld a,(IRQ_SEL)
        ld l,a
        ld a,(IRQ_MAP)
        nextreg 0x56,a          ; the state page goes out here: everything it holds is read above
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,l
        out (c),a
        pop hl
        pop bc
        pop af
        ei
        reti

; ---- the image table ----

; BC = a graphic's address (an old image): Z = VK, VG set and the image draws something; NZ = nothing to toggle.
a2id:   ld hl,-SITE_LOCAL_GFX_SMALL
        add hl,bc
        jr c,.s
        ld hl,-SITE_LOCAL_GFX_TILE
        add hl,bc
        jr c,.t
        ld hl,-SITE_LOCAL_GFX_BIG
        add hl,bc
        jr c,.b
.no:    or 1
        ret
.s:     ld a,h
        cp 4                    ; not-address: 64 images of 16 bytes is 4 pages of 256
        jr nc,.no
        ld a,l
        and 15
        jr nz,.no
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        srl h
        rr l
        ld a,1
        jr setid
.t:     ld a,h
        cp 32                   ; not-address: 254 images of 32 bytes are below 32 pages of 256
        jr nc,.no
        ld a,l
        and 31
        jr nz,.no
        ld b,5
.t5:    srl h
        rr l
        djnz .t5
        ld a,l
        cp NTILE
        jr nc,.no
        ld h,0
        ld bc,IDT
        add hl,bc
        ld a,3
        jr setid
.b:     ld a,h
        cp 14                   ; not-address: 72 images of 48 bytes are below 14 pages of 256
        jr nc,.no
        ld a,l
        and 15
        jr nz,.no
        ld b,4
.b4:    srl h
        rr l
        djnz .b4
        ld a,l
        cp 216                  ; not-address: 72 images of 3 sixteens
        jr nc,.no
        ld h,high T48
        ld a,(hl)
        cp 255
        jr z,.no
        add a,IDB
        ld l,a
        ld h,0
        ld a,2
; A = kind, HL = image id: Z = to toggle, NZ = the image draws nothing
setid:  ld (VK),a
        ld (VG),hl
        ld bc,BL
        add hl,bc
        ld a,(hl)
        or a
        ret

tog:    push de
        call toggle
        pop de
        ret

; VG image id, D y, E x: XOR the image.
toggle: ld hl,EX
        ld bc,128
.s:     ld a,e
        cpir
        jr nz,.new
        push hl
        push bc
        dec l
        ld h,high ES
        ld a,(hl)
        cp 2
        jr nz,.nx
        ld h,high EY
        ld a,(hl)
        cp d
        jr nz,.nx
        ld h,high GL
        ld a,(VG)
        cp (hl)
        jr nz,.nx
        ld h,high GH
        ld a,(VG+1)
        cp (hl)
        jr nz,.nx
        ld h,high ES
        ld (hl),1               ; taken off, still showing
        pop bc
        pop hl
        ret
.nx:    pop bc
        pop hl
        ld a,b
        or c
        jr nz,.s
.new:   ld a,(VK)
        cp 2
        jr c,.small
        cp 4
        jr nc,.small
        ; big and tile: entries 0-23; one that holds the same image needs no upload
        ld hl,GL
        ld b,24
.r1:    ld a,(VG)
        cp (hl)
        jr nz,.r1n
        inc h
        ld a,(VG+1)
        cp (hl)
        jr nz,.r1h
        inc h
        ld a,(hl)
        cp 2
        jr nc,.r1h2
        ld a,l
        jr .set
.r1h2:  dec h
.r1h:   dec h
.r1n:   inc l
        djnz .r1
        ld hl,ES
        ld bc,24
        xor a
        cpir
        jr z,.fb
        ld hl,ES
        ld bc,24
        ld a,1
        cpir
        jr nz,.full
.fb:    dec hl
        ld a,l
        push af
        push de
        call upload
        pop de
        pop af
        jr .set
.small: ld hl,ES+24
        ld bc,104
        xor a
        cpir
        jr z,.fs
        ld hl,ES+24
        ld bc,104
        ld a,1
        cpir
        jr nz,.full
.fs:    dec hl
        ld a,l
.set:   ld l,a
        ld h,high EX
        ld (hl),e
        inc h
        ld (hl),d
        inc h
        ld a,(VG)
        ld (hl),a
        inc h
        ld a,(VG+1)
        ld (hl),a
        inc h
        ld (hl),2
        ld a,l
        jr show
.full:  ld hl,OVF
        inc (hl)
        ret

; A = entry: its pattern slot gets the image (big, tile)
upload: ld (VE),a
        ld hl,(VG)
        ld a,(VK)
        cp 2
        jr nz,.tile
        ld a,l
        sub IDB
        ld e,a                  ; the big image number 0-71
        and 31
        add a,high ST
        ld h,a
        ld l,0
        ld a,e
        srl a
        srl a
        srl a
        srl a
        srl a
        add a,PAT_B
        ld d,0                  ; 256 bytes
        jr .go
.tile:  ld bc,-IDT
        add hl,bc
        ld e,l                  ; the tile image number 0-253
        ld a,e
        and 63
        srl a
        add a,high ST
        ld h,a
        ld a,e
        and 1
        rrca
        ld l,a
        ld a,e
        rlca
        rlca
        and 3
        add a,PAT_T
        ld d,128
.go:    push af
        ld a,(VE)
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop af
        nextreg 0x56,a
        ld b,d
        ld c,0x5B
        otir
        nextreg 0x56,STATE
        ret

; A = entry: its sprites from the table
show:   ld (VE),a
        cp 104
        ret nc
        ld l,a
        ld h,high EX
        ld e,(hl)
        inc h
        ld d,(hl)               ; D y, E x
        ld a,(VK)
        cp 2
        jr nz,.nb
        ld a,e
        cp 128
        jr c,.nb
        cp 248
        jr nc,.neg
        ld a,(VE)               ; a big image off the screen: nothing drawn
        jp hide
.neg:   and 0xFC                ; a big image past the left edge: the plotter draws its last columns
        sub 240                 ; not-address: (E and 0xFC) - 240 = 8 or 12 half-pixels
        ld l,a
        ld h,0
        add hl,hl
        jr .y
.nb:    ld a,e
        and 0x7C
        ld l,a
        ld h,0
        add hl,hl
        ld bc,32
        add hl,bc               ; HL = x + 32 (the sprite plane's border)
.y:     ld a,d
        add a,32
        ld d,a
        ld c,0x80
        jr nc,.yc
        inc c
.yc:    ld a,(VK)
        cp 2
        jr z,.big
        cp 3
        jr z,.tile
        ; small or shot: one sprite on a resident pattern
        cp 4
        ld a,112                ; not-address: the shot's pattern number (2 x 56)
        jr z,.pn
        ld a,(VG)
        add a,48                ; not-address: the first small pattern number (2 x 24)
.pn:    srl a
        ld e,a
        jr nc,.h0
        set 6,c
.h0:    ld a,(VK)
        cp 4
        ld b,0
        jr nz,.sp
        ld b,0x30
.sp:    ld a,(VE)
        add a,24
        jp spr
.tile:  ld a,(VE)
        ld e,a
        ld b,0x20
        add a,a
        push af
        call spr
        pop af
        inc a                   ; the second sprite of a tile entry stays off
        nextreg 0x34,a
        nextreg 0x38,0
        ret
.big:   ld a,(VE)
        ld e,a
        ld b,0x10
        add a,a
        push af
        push hl
        push bc
        call spr
        pop bc
        pop hl
        push de
        ld de,16
        add hl,de
        pop de
        ld a,(VE)
        ld e,a
        set 6,c
        pop af
        inc a
        jp spr

; A sprite index, HL x, D y, E pattern slot, B palette << 4, C the fifth attribute byte
spr:    nextreg 0x34,a
        ld a,l
        nextreg 0x35,a
        ld a,d
        nextreg 0x36,a
        ld a,h
        and 1
        or b
        nextreg 0x37,a
        ld a,e
        or 0xC0
        nextreg 0x38,a
        ld a,c
        nextreg 0x39,a
        ret

; A = entry: its sprites off
hide:   cp 24
        jr nc,.s
        add a,a
        nextreg 0x34,a
        nextreg 0x38,0
        inc a
        jr .o
.s:     cp 104
        ret nc
        add a,24
.o:     nextreg 0x34,a
        nextreg 0x38,0
        ret
rom_end:

; ---- setup: patterns of the small images and the shot, the sprite palette, the clip window ----
        ORG HW_SCREEN+0x9000; not-address: size, mask or offset
setup:  ld bc,HW_PORT_SPRITE_SLOT
        ld a,24
        out (c),a
        nextreg 0x55,PAT_S
        ld hl,HW_SCREEN+0x6000; not-address: size, mask or offset
        ld d,32
        call .patterns
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,56
        out (c),a
        nextreg 0x55,PAT_P
        ld hl,HW_SCREEN+0x6000; not-address: size, mask or offset
        ld d,1
        call .patterns
        nextreg 0x55,5
        jr .palette
.patterns:
        ld bc,0x5B
        otir
        dec d
        jr nz,.patterns
        ret
.palette:
        nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours
        ld d,16
.k:     ld e,0
.n:     xor a
        ld a,e
        cp 1
        ld a,0
        jr nz,.w
        ld a,(hl)
.w:     nextreg 0x41,a
        inc e
        ld a,e
        cp 16
        jr nz,.n
        inc hl
        dec d
        jr nz,.k
        nextreg 0x4B,0
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2          ; sprite clip window: the play area (the game draws nothing above line 32)
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,32
        nextreg 0x19,191
        nextreg 0x15,0x01
        ret
; the ink of each palette offset: RRRGGGBB. 0 small, 1 big, 2 tile, 3 shot, the rest white
colours: DB 0xFC,0xFF,0xE3,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF
setup_end:

        SAVEBIN "cn2_rom.bin",0x2800,rom_end-0x2800
        SAVEBIN "cn2_setup.bin",HW_SCREEN+0x9000,setup_end-(HW_SCREEN+0x9000); not-address: size, mask or offset

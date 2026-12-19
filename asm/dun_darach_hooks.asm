; Dun Darach (Gargoyle Games, 48K) - the hero and the street people as hardware sprites (games/dun_darach.md).
; Every game address is a SITE_* name (docs/sites/dun_darach.json); hardware values are HW_* names.
; The game composes a 34-byte-a-line back buffer, copies it to the screen at the start of each cycle, erases the
; figures by save-under and draws them again. The patch:
; - the figure stores (hero loop, the shared plotter's three stores) become NOP: the buffer keeps the scenery only;
; - e_hero (after the hero draw): the hero's graphic (pointer, lines, bytes a line left by the plotter) is copied
;   into a clean scratch buffer at the hero's place, which becomes 16 x 16 sprites;
; - e_fig (the CALL of the shared plotter for a street figure, A = 0): the plotter runs (stores off), then the
;   same plotter, copied into the hook page by the build with its buffer base and save list moved to scratch areas,
;   draws the figure into the clean scratch buffer, which becomes sprites (alternate registers, IX, IY kept);
; - e_commit (the CALL of the window copier): the copy, then the sprites made since the last copy are shown and the
;   rest hidden; patterns alternate between two halves of the pattern RAM so no shown pattern is overwritten.
; Hooks are in the alt ROM image at ROM_ORG; the work is in the state page, mapped at slot 0 inside the hooks with
; interrupts as the caller had them (the game runs IM 1 with interrupts on; one taken there is deferred: isr, LEAVE).

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin, outside the game's memory
STATE   EQU 21          ; not-address: state page (8K page), at slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
STRIDE  EQU 34          ; not-address: back buffer bytes a line
COPY    EQU 0x0800      ; not-address: the plotter copy in the state page (the build puts it there)
PATBUF  EQU 0x0B00      ; not-address: the pattern being made, 128 bytes
T1H     EQU 0x0C        ; not-address: high byte of table 1 (4 x 256) in the state page
SCR     EQU 0x1000      ; not-address: the clean scratch buffer, 88 lines of STRIDE
SLIST   EQU 0x1BB0      ; not-address: the copy's save list
STAGE   EQU 0x1E00      ; not-address: 64 staged sprites x 5 attribute bytes
V_SPD   EQU 0x1F40      ; the caller's speed
V_DROP  EQU 0x1F41      ; sprites left out (no room)
V_N     EQU 0x1F42      ; sprites staged since the last commit
V_SHOWN EQU 0x1F43      ; sprites shown by the last commit
V_HALF  EQU 0x1F44      ; first pattern number of the half being filled (0 / 64)
V_CLS   EQU 0x1F45
V_COL   EQU 0x1F46
V_ROW   EQU 0x1F47
V_W     EQU 0x1F48
V_H     EQU 0x1F49
V_TX    EQU 0x1F4A
V_TY    EQU 0x1F4B
V_RECT  EQU 0x1F4C      ; 2
V_ANY   EQU 0x1F4E
V_LINES EQU 0x1F4F
V_M2    EQU 0x1F50

V_PEND  EQU 0x1F51      ; an interrupt came while the state page was in (isr below): the handler is owed

; Interrupts stay as the caller had them inside the hooks (card patch.isr-deferral): one accepted while the state
; page is at slot 0 lands on isr (page 0x0038), which notes it and returns with interrupts off; LEAVE then runs the
; ROM's IM 1 handler (RST 0x38, it ends with EI) at the caller's speed, so no frame interrupt is lost.
        MACRO ENTER
        push af
        push bc
        push de
        push hl
        ld a,i                  ; HLIB_IFF_DI with the second read 38 T later: P/V 0 can be an interrupt accepted
        jp pe,$+7               ; at the end of the first read; the read after it is past that window
        ex (sp),hl
        ex (sp),hl
        ld a,i
        di
        push af
        nextreg HW_NR_MMU0,STATE
        HLIB_SPEED_IN V_SPD
        xor a
        ld (V_PEND),a
        pop af
        push af
        HLIB_IFF_EI
        ENDM
        MACRO LEAVE
        di
        HLIB_SPEED_OUT_A V_SPD
        ld a,(V_PEND)
        ld l,a
        nextreg HW_NR_MMU0,ROMPG
        pop af
        jp po,$+10              ; interrupts were off: stay off
        dec l
        jr nz,$+5               ; none owed: EI
        rst 0x38                ; the owed handler (ends with EI)
        jr $+3
        ei
        pop hl
        pop de
        pop bc
        pop af
        ENDM

        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

        ORG 0x386E
; ---- LD A,(depth flags) after the hero draw -> JP e_hero ----
e_hero: ENTER
neg_hero:
        call hero_make
        LEAVE
        ld a,(SITE_LOCAL_DEPTH_FLAGS)
        jp SITE_LOCAL_HERO_NEXT
; ---- CALL plotter (A = 0) -> CALL e_fig: the plotter, then the figure's sprites (IX = the record) ----
e_fig:  call SITE_LOCAL_STREET_PLOTTER
        ENTER
neg_fig:
        call fig_make
        LEAVE
        ret
; ---- CALL copier -> CALL e_commit: the copy, then the sprites of the copied frame ----
e_commit:
        call SITE_LOCAL_COPIER_ENTRY
        ENTER
neg_commit:
        call commit
        LEAVE
        ret
rom_end:

; ---- the state page ----
        ORG 0
        ds 0x38
; isr: an IM 1 interrupt while the state page is in: noted for LEAVE; interrupts stay off until then
isr:    push af
        ld a,1
neg_isr:
        ld (V_PEND),a
        pop af
        ret
; hero_make: the hero's graphic into the scratch buffer at its place, then sprites. Keeps nothing.
hero_make:
        ld a,(SITE_LOCAL_HERO_FRAME)
        or a
        ret z
        ld a,(SITE_LOCAL_PLOT_GRAPHIC+2)
        or a
        ret z
        ld (V_H),a
        ld a,(SITE_LOCAL_PLOT_GRAPHIC+3)
        or a
        ret z
        ld (V_W),a
        ld hl,(SITE_LOCAL_PLOT_GRAPHIC)
        ld de,SCR+SITE_LOCAL_HERO_POS-SITE_LOCAL_WINDOW_BUFFER
        cp 2
        jr nz,.w
        inc de
.w:     push de
        ld a,(V_H)
        ld c,a
.row:   push bc
        push de
        ld a,(V_W)
        ld c,a
        ld b,0
        ldir
        pop de
        ex de,hl
        ld bc,STRIDE
        add hl,bc
        ex de,hl
        pop bc
        dec c
        jr nz,.row
        pop hl
        ld a,1
        jp rect

; fig_make: IX = the record. The plotter copy draws the figure into the scratch buffer, then sprites.
; Keeps the alternate registers, IX and IY (the copy uses EXX and EX AF,AF').
fig_make:
        exx
        push bc
        push de
        push hl
        exx
        ex af,af'
        push af
        ex af,af'
        push ix
        push iy
        ld hl,0
        ld (SLIST),hl
        xor a
        call COPY
        ld hl,(SLIST)
        ld a,h
        or l
        jr z,.out
        ld a,(SLIST+2)
        or a
        jr z,.out
        ld (V_W),a
        ld a,(SLIST+3)
        or a
        jr z,.out
        ld (V_H),a
        ld a,2
        call rect
.out:   pop iy
        pop ix
        ex af,af'
        pop af
        ex af,af'
        exx
        pop hl
        pop de
        pop bc
        exx
        ret

; rect: HL = the rectangle's first byte in the scratch buffer, A = class, V_W bytes x V_H lines.
; Every 16 x 16 block with a pixel becomes a staged sprite; the rectangle is cleared.
rect:   ld (V_CLS),a
        ld (V_RECT),hl
        ld de,SCR
        or a
        sbc hl,de
        ld bc,STRIDE
        ld e,0
.dv:    or a
        sbc hl,bc
        jr c,.dd
        inc e
        jr .dv
.dd:    add hl,bc
        ld a,l
        ld (V_COL),a
        ld a,e
        ld (V_ROW),a
        xor a
        ld (V_TY),a
.ty:    xor a
        ld (V_TX),a
.tx:    call tile
        ld a,(V_TX)
        inc a
        ld (V_TX),a
        add a,a
        ld hl,V_W
        cp (hl)
        jr c,.tx
        ld a,(V_TY)
        inc a
        ld (V_TY),a
        add a,a
        add a,a
        add a,a
        add a,a
        ld hl,V_H
        cp (hl)
        jr c,.ty
        ret

; tile: the block (V_TX, V_TY) of the rectangle -> PATBUF (cleared from the scratch buffer), then a staged sprite
tile:   ld a,(V_TY)
        add a,a
        add a,a
        add a,a
        add a,a
        ld c,a
        ld a,(V_H)
        sub c
        cp 16
        jr c,.l1
        ld a,16
.l1:    ld (V_LINES),a
        ld hl,(V_RECT)
        ld a,(V_TY)
        or a
        jr z,.t0
        ld b,a
        ld de,STRIDE*16
.t1:    add hl,de
        djnz .t1
.t0:    ld a,(V_TX)
        add a,a
        ld e,a
        ld d,0
        add hl,de
        inc a
        ld b,a
        ld a,(V_W)
        cp b
        ld a,0
        jr c,.n2
        jr z,.n2
        dec a
.n2:    ld (V_M2),a
        xor a
        ld (V_ANY),a
        ld de,PATBUF
        ld a,(V_LINES)
        ld b,a
.ln:    push bc
        ld a,(hl)
        ld (hl),0
        call pat4
        inc hl
        ld a,(V_M2)
        and (hl)
        ld c,a
        ld a,(V_M2)
        or a
        jr z,.s2
        ld (hl),0
.s2:    ld a,c
        call pat4
        dec hl
        ld bc,STRIDE
        add hl,bc
        pop bc
        djnz .ln
        ld a,(V_LINES)
        ld b,a
        ld a,16
        sub b
        jr z,.full
        add a,a
        add a,a
        add a,a
        ld b,a
        xor a
.z:     ld (de),a
        inc de
        djnz .z
.full:  ld a,(V_ANY)
        or a
        ret z
        ld a,(V_COL)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(V_TX)
        add a,a
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,0
        add hl,de
        ld de,32
        add hl,de
        push hl
        ld de,32+256
        or a
        sbc hl,de
        pop hl
        ret nc
        ld a,(V_N)
        cp 64
        jr c,.ok
        ld a,(V_DROP)
        inc a
        jr z,.cap
        ld (V_DROP),a
.cap:   ret
.ok:    ld b,a
        ld a,(V_HALF)
        add a,b
        ld c,a
        push hl
        push bc
        srl a
        jr nc,.e
        or 0x80
.e:     ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,PATBUF
        ld bc,0x805B            ; not-address: 128 bytes to the pattern port 0x5B
        otir
        pop bc
        ld a,b
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,de
        ld de,STAGE
        add hl,de
        ex de,hl
        pop hl
        ld a,l
        ld (de),a
        inc de
        ld a,(V_TY)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,32+48
        ld l,a
        ld a,(V_ROW)
        add a,l
        ld (de),a
        inc de
        ld a,(V_CLS)
        rlca
        rlca
        rlca
        rlca
        or h
        ld (de),a
        inc de
        ld a,c
        srl a
        or 0xC0
        ld (de),a
        inc de
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        ld (de),a
        ld hl,V_N
        inc (hl)
        ret

; pat4: A = 8 pixels -> 4 pattern bytes at DE (DE + 4), V_ANY gets them. Keeps HL, BC.
pat4:   push hl
        ld l,a
        ld a,(V_ANY)
        or l
        ld (V_ANY),a
        ld h,T1H
        ld a,(hl)
        ld (de),a
        inc de
        inc h
        ld a,(hl)
        ld (de),a
        inc de
        inc h
        ld a,(hl)
        ld (de),a
        inc de
        inc h
        ld a,(hl)
        ld (de),a
        inc de
        pop hl
        ret

; commit: the staged sprites shown (sprite 0 up), the rest of the last ones hidden, the other pattern half next
commit: ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(V_N)
        or a
        jr z,.h
        ld b,a
        ld hl,STAGE
        ld c,0x57               ; not-address: the sprite attribute port
.s:     push bc
        ld b,5
        otir
        pop bc
        djnz .s
.h:     ld a,(V_N)
        ld e,a
        ld a,(V_SHOWN)
        sub e
        jr c,.d
        jr z,.d
        ld b,a
        ld c,0x57               ; not-address: the sprite attribute port
        xor a
.hd:    out (c),a
        out (c),a
        out (c),a
        out (c),a
        djnz .hd
.d:     ld a,(V_N)
        ld (V_SHOWN),a
        xor a
        ld (V_N),a
        ld a,(V_HALF)
        xor 64
        ld (V_HALF),a
        ret
page_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        ld hl,colours           ; class n: index 16 n + 1 = ink
        ld d,0
.c:     ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a
        ld a,(hl)
        nextreg 0x41,a
        inc hl
        inc d
        ld a,d
        cp 4
        jr nz,.c
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01       ; sprites on, S over L over U
        ret
colours:                        ; RRRGGGBB: 0 -, 1 the hero, 2 street people, 3 -
        db 0x00,0x00,0x00,0x00
setup_end:

        SAVEBIN "dund_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "dund_page.bin",0,page_end
        SAVEBIN "dund_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

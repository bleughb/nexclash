; Halls of the Things (Crystal Computing 1983, 48K): every figure cell of the game's one plotter as a hardware sprite, its cell left black.
; Engine nexclash/halls_of_the_things.py, facts games/halls_of_the_things.md; every game address is a SITE_* name (docs/sites/halls_of_the_things.json).
; The game draws every cell of its 32 x 24 window with one routine (A = code, H = row, L = column). The hook is that routine again with its
; eight rows unrolled; a figure code gets an empty cell, its attribute, and a sprite of the ready-made picture. Sprites belong to CELLS:
; a map of 768 bytes holds each cell's sprite number (0 = none). Every screen clear hides them all. No speed change: T is counted at 3.5 MHz
; to stay near the original's. R is counted by the game for its random numbers, so every path leaves R as the original would.
        DEVICE ZXSPECTRUMNEXT
CODE_ORG EQU 0xEE00                             ; not-address: free memory of the game (zeros at the start, never written)
SLOTS   EQU 0xF000                              ; not-address: a sprite number a cell of the window, 768
TAB2    EQU 0xF500                              ; not-address: by picture number: attribute 2 (palette offset); +64 in the white mode
TAB3    EQU 0xF400                              ; not-address: attribute 3 (on show, pattern)
TAB4    EQU 0xF300                              ; not-address: attribute 4 (four bits, the pattern's half)
FIGTAB  EQU 0xF600                              ; not-address: by code: the picture number, 0 = no figure
FREE    EQU 0xF700                              ; not-address: how many sprites are free, then their numbers
PG_PAT  EQU 28                                  ; not-address: 8K page of the patterns
PICS    EQU 34                                  ; not-address: figure pictures
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
WHITE   EQU 7                                   ; not-address: the attribute of the white mode
P_ATTR  EQU 0x57                                ; not-address: the sprite attribute port
P_PATT  EQU 0x5B                                ; not-address: the sprite pattern port

; R at each path's end: what the original's fetches add, less the hook's (nexclash/halls_of_the_things.py measures; the verify compares R)
K_PLAIN EQU 0x7B                                ; not-address: R
K_FREE  EQU 0x6D                                ; not-address: R
K_NEW   EQU 0x63                                ; not-address: R
K_KEPT  EQU 0x6D                                ; not-address: R
K_CLEAR EQU 0x6C                                ; not-address: R
K_FULL  EQU 0x21                                ; not-address: R

        MACRO RSET k
        ld a,r
        ld b,a
        add a,k
        xor b
        and 0x7F
        xor b
        ld r,a
        ENDM
        MACRO RDONE k
        RSET k
        pop bc
        pop af
        pop de
        pop hl
        ret
        ENDM
; code in reg -> C = its attribute, HL = the cell's first screen byte; A kept; HL as it came left on the stack by the caller
        MACRO ADDR reg
        push hl
        push hl
        ld h,high SITE_LOCAL_TABLE_ATTR
        ld l,reg
        ld c,(hl)
        pop hl
        ld de,SITE_LOCAL_TABLE_ROWS
        push hl
        ld l,h
        ld h,0
        add hl,hl
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        pop hl
        ld h,0
        add hl,de
        ENDM
; HL = row, column -> HL = the cell's attribute byte
        MACRO ATTRAT
        ld a,l
        add a,a
        add a,a
        add a,a
        srl h
        rra
        srl h
        rra
        srl h
        rra
        ld l,a
        ld de,HW_ATTR
        add hl,de
        ENDM
; HL = attribute byte -> HL = the cell's place in the sprite map
        MACRO MAPAT
        ld a,h
        add a,high SLOTS - high HW_ATTR
        ld h,a
        ENDM
; C = slot's... A = sprite number, D = row, E = column: the sprite's five bytes
        MACRO SHOW k
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,e
        add a,a
        add a,a
        add a,a
        add a,31                                ; 32 - 1: the picture's margin
        out (P_ATTR),a
        sbc a,a
        and 1
        ld c,a
        ld a,d
        add a,a
        add a,a
        add a,a
        add a,31
        out (P_ATTR),a
        ld a,(v_code)
        ld l,a
        ld h,high TAB2
        ld a,(hl)
        or c
        out (P_ATTR),a
        dec h
        ld a,(hl)
        out (P_ATTR),a
        dec h
        ld a,(hl)
        out (P_ATTR),a
        RDONE k
        ENDM

        ORG CODE_ORG
h_plot: push hl
        push de
        push af
        push bc
        ld e,a
        ld d,high FIGTAB
        ld a,(de)
        or a
        jp nz,fig
        ld a,e
        ADDR a
        push hl
        ld l,a
        ld h,high (SITE_LOCAL_TABLE_ATTR / 8)   ; HL = the code's 8 bytes: the table + 8 x code
        add hl,hl
        add hl,hl
        add hl,hl
        pop de
        DUP 8
        ld a,(hl)
        ld (de),a
        inc l
        inc d
        EDUP
        pop hl
        ATTRAT
        ld a,(SITE_LOCAL_VAR_WHITE)
        or a
        jr nz,.white
        ld (hl),c
        jr .at
.white: ld (hl),WHITE
        nop                                     ; the fetches of the original's longer branch
        nop
.at:    MAPAT
        ld a,(hl)
        or a
        jp nz,free
        RDONE K_PLAIN

; the cell had a figure and gets none: its sprite off, the number back
free:   ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
neg_free:
        ld (hl),0
        ld c,a
        xor a
        out (P_ATTR),a
        out (P_ATTR),a
        out (P_ATTR),a
        out (P_ATTR),a
        ld hl,FREE
        inc (hl)
        ld l,(hl)
        ld (hl),c
        RDONE K_FREE

fig:    ld (v_code),a
        ADDR e
        ex de,hl
        xor a
        DUP 8
        ld (de),a
        inc d
        EDUP
        pop hl                                  ; row, column
        ld d,h
        ld e,l
        push de
        ATTRAT
        ld a,(SITE_LOCAL_VAR_WHITE)
        or a
        jr nz,f_white
        ld (hl),c
        nop
        jr f_at
f_white:
        ld (hl),WHITE
        ld a,(v_code)
neg_white:
        add a,64                                ; the same picture, all white
        ld (v_code),a
f_at:   pop de
        MAPAT
        ld a,(hl)
        or a
neg_kept:
        jr nz,have
        push hl
        ld hl,FREE
        ld a,(hl)
        or a
        jr z,full
        dec (hl)
        ld l,a
        ld a,(hl)
        pop hl
        ld (hl),a
        SHOW K_NEW
have:   SHOW K_KEPT
; no sprite left (never seen): the original plots the figure
full:   ld a,(v_code)                           ; bit 6: the white path, which is one fetch longer here and again in the original
        rlca
        rlca
        and 1
        ld h,a
        ld a,r
        ld b,a
        sub h
        add a,K_FULL
        xor b
        and 0x7F
        xor b
        ld r,a
        pop hl
        pop bc
        pop af
        push af
        push bc
        ex de,hl
        jp SITE_PLOTTER_ENTRY + 4               ; behind its own four pushes

; ---- a screen clear: every sprite off, the map empty, every number free. CALLed in place of LD HL,the screen ----------------
h_clear: push af
        push bc
        push de
        push hl
neg_clear:
        call wipe
        RSET K_CLEAR
        pop hl
        pop de
        pop bc
        pop af
        ld hl,HW_SCREEN
        ret
wipe:   ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld d,128
.h:     out (P_ATTR),a
        out (P_ATTR),a
        out (P_ATTR),a
        out (P_ATTR),a
        dec d
        jr nz,.h
        ld hl,SLOTS
        ld (hl),a
        ld de,SLOTS + 1
        ld bc,767
        ldir
        ld hl,FREE
        ld (hl),127
        ld a,127
.f:     inc l
        ld (hl),a
        dec a
        jr nz,.f
        ret
v_code: db 0
code_end:

; =============================== the start-up, called once by the loader stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,colours
        ld b,9 * 16                             ; not-address: the eight kinds' sixteen colours and the white ones
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        nextreg 0x51,PG_PAT
        ld hl,SLOT1
        ld d,PICS
.t:     ld bc,0x8000 + P_PATT                  ; not-address: 128 bytes to the pattern port
.o:     outinb
        djnz .o
        dec d
        jr nz,.t
        nextreg 0x51,0xFF
        nextreg 0x15,0x01                       ; sprites on
        ret
colours: ds 9 * 16                              ; stored by the build
setup_end:

        SAVEBIN "halls_code.bin",CODE_ORG,code_end-CODE_ORG
        SAVEBIN "halls_setup.bin",SETUP_ORG,setup_end-SETUP_ORG
        SAVEBIN "halls_area.bin",CODE_ORG,FREE + 128 - CODE_ORG ; the whole work area at scratch.area: the divergence check watches it

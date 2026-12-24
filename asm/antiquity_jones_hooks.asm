; Antiquity Jones (128K): the figures as hardware sprites over the game's own pixels (overlay). Engine nexclash/antiquity_jones.py,
; facts games/antiquity_jones.md, sites docs/sites/antiquity_jones.json (every game address below is a SITE_* name).
;
; The game XORs each figure (16 x 16, 1 bit) into the screen through one plotter and never writes an attribute, so the ULA is
; left exactly as it is. The plot CALL sites in the pass over the 12 figure records are wrapped: a record owns two sprites
; (slot 2r + parity); at plot entry the NEW appearance is shown in the idle slot, at exit the old slot is hidden and the
; parity flips, so the figure's ink is covered from the first plot row to the last. The game never erases the figures of the old
; room: the room draw wipes them row by row, so the sprites stand and their clip window closes with it (h_row); at the exit to
; BASIC they stand until BASIC's CLS has wiped them (hk_int, for a few interrupts). Hooks live in the free RAM hole (bank 5 / 2), no alt ROM: the 128K ROM 1 is live.
; The patterns (54 frames x 128 bytes, 4 bit, ink = index 1) are uploaded by the loader stub's setup from its upper page.

        DEVICE ZXSPECTRUMNEXT

ST        EQU SITE_SCRATCH_AREA                 ; code from here; state and tables above
V_PAR     EQU ST + 0x1000                       ; not-address: 12 bytes, the live sprite (0/1) of each sprite pair
V_MAP     EQU V_PAR + 12                        ; not-address: 12 bytes, the sprite pair of each record (the depth sort swaps records)
V_I       EQU V_MAP + 12                       ; not-address: the I register at the exit to BASIC
V_LEFT    EQU V_I + 1                          ; not-address: interrupts hk_int waits at most
IM2_PAGE  EQU 0x82                             ; not-address: 257 bytes from 0x8200, the vectors after the exit (each byte 0x81)
IM2_JP    EQU 0x8181                           ; not-address: where they lead: JP hk_int
LEFT_MAX  EQU 8                                ; not-address: hide after so many interrupts whatever the screen holds
HUD_LINE6 EQU 0x4622                           ; not-address: "ANTI" of the top line, pixel line 6 of 0-7: zero when the CLS is that far
NPLAYER   EQU 6                                ; not-address: images 0-5 are Jones
NREC      EQU 12                                ; not-address: figure records
NSPR      EQU 24                                ; not-address: sprites used (two a record)
PATBASE   EQU 0xE000                            ; not-address: the stub bank's upper page where the setup finds the patterns
NPAT      EQU 27                                ; not-address: 256-byte blocks of patterns (54 x 128 bytes)

        MACRO SHOW tp, im, fr, yy, xx, lx, lc, lp
        ld a,b
        nextreg 0x34,a
        ld hl,(SITE_LOCAL_GFX_BASE_VAR)
        ld a,(ix+im)
        add a,a
        add a,l
        ld l,a
        jr nc,.n
        inc h
.n:     ld a,(hl)
        add a,(ix+fr)
        ld c,a                                  ; the pattern number: the game's own frame number
        ld a,(ix+xx)
lx:     and 0xFE
        ld l,a
        ld h,0
        ld de,32
        add hl,de
        ld a,l
        nextreg 0x35,a
        ld a,(ix+yy)
        add a,32
        nextreg 0x36,a
        ld a,(ix+im)                            ; the colour block: 0 for every picture of Jones (the last room gives him type 6), else the type
        cp NPLAYER
        ld a,0
lp:     jr c,.p
        ld a,(ix+tp)
.p:
lc:     swapnib
        or h
        nextreg 0x37,a
        ld a,c
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        ld a,c
        srl a
        or 0xC0
        nextreg 0x38,a
        ret
        ENDM

        MACRO HKIN shw
        push af
        push bc
        push de
        push hl
        call hk_q
        ld a,(hl)
        xor 1
        ld c,a
        ld a,e
        add a,a
        or c
        ld b,a                                  ; the idle sprite of the record
        call shw
        pop hl
        pop de
        pop bc
        pop af
        ret
        ENDM

        ORG ST

; ---- the hooks: CALL site -> CALL hook ------------------------------------------------------------------------
h_pair: call hk_in_new
neg_pair: call SITE_LOCAL_PLOT_PAIR_ENTRY
        jp hk_out_flip
h_draw: call hk_in_new
        call SITE_LOCAL_PLOT_DRAW_ENTRY
        jp hk_out_flip
h_erase: call SITE_LOCAL_PLOT_ERASE_ENTRY
neg_erase: jp hk_out_hide
h_spawn: call hk_in_cur
        call SITE_LOCAL_PLOT_ERASE_ENTRY
        jp hk_out_flip
h_swap: push af
        push bc
        push de
        push hl
        call hk_rec
        ld e,a
        ld d,0
        ld hl,V_MAP
        add hl,de
        ld c,(hl)
        inc hl
        ld a,(hl)
        ld (hl),c
        dec hl
        ld (hl),a
        pop hl
        pop de
        pop bc
        pop af
        push ix                                 ; the displaced PUSH IX / POP HL
        pop hl
        jp SITE_LOCAL_RECORD_SWAP + 3
h_room: call SITE_LOCAL_ROOM_DRAW               ; the old room's figures stand while it is wiped (h_row)
        call hk_hide_all
        nextreg 0x1C,0x02                       ; the clip window open again
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        ret
h_row:  ld a,(SITE_LOCAL_PLOT_ROW)              ; a row of the room is drawn: no sprite above its lower edge
        push af
        inc a
        add a,a
        add a,a
        add a,a
        nextreg 0x1C,0x02
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,a
        nextreg 0x19,191
        pop af
        ret
h_start: call hk_hide_all
        jp SITE_SCREEN_CLEAR
h_exit: push af
        push bc
        push de
        push hl
        ld a,i                                  ; IFF once: I as a value, for hk_int to put back; the interrupt flag is not read
        ld (V_I),a
        ld a,LEFT_MAX
        ld (V_LEFT),a
        ld hl,IM2_PAGE * 256
        ld de,IM2_PAGE * 256 + 1
        ld bc,256                               ; not-address: 257 vector bytes
        ld (hl),IM2_JP & 0xFF
        ldir
        ld a,0xC3                               ; JP
        ld (IM2_JP),a
        ld hl,hk_int
        ld (IM2_JP + 1),hl
        ld a,IM2_PAGE
neg_im: ld i,a
        im 2
        pop hl
        pop de
        pop bc
        pop af
        ld bc,36769                             ; not-address: the displaced LD BC,nn operand
        jp SITE_LOCAL_EXIT_RETURN_TO_BASIC + 7  ; the RET

; an interrupt after the exit to BASIC: the sprites go when BASIC's CLS has wiped seven of each cell's eight lines
hk_int: push af
        push hl
        ld hl,V_LEFT
        dec (hl)
        jr z,.go
        ld hl,(HUD_LINE6)
        ld a,h
        or l
        ld hl,(HUD_LINE6 + 2)
        or h
        or l
        jr nz,.on
.go:    call hk_hide_all
        ld a,(V_I)
        ld i,a
        im 1
.on:    pop hl
        pop af
        jp 0x0038                               ; not-address: the ROM's own interrupt routine

; ---- helpers ------------------------------------------------------------------------------------------------
; A = record number of IX (the table's records are 15 bytes apart; offset * 17 = 255 * r)
hk_rec: ld a,ixl
        sub SITE_FIGURE_TABLE & 0xFF
        ld d,a
        ld e,17                                 ; not-address: 255 / 15
        mul d,e
        ld a,e
        add a,255                               ; not-address: carry when E is not 0
        ld a,d
        adc a,0
        ret

; E = the sprite pair of the record IX, HL = its parity byte
hk_q:   call hk_rec
        ld e,a
        ld d,0
        ld hl,V_MAP
        add hl,de
        ld e,(hl)
        ld hl,V_PAR
        add hl,de
        ret

hk_in_new: HKIN hk_show_new
hk_in_cur: HKIN hk_show_cur

; show the new / the current appearance of the record IX in sprite B
hk_show_new: SHOW 5, 6, 7, 8, 9, neg_x, neg_col, neg_type
hk_show_cur: SHOW 0, 1, 2, 3, 4, neg_x2, neg_col2, neg_type2

hk_hide_slot:
        ld a,b
        nextreg 0x34,a
        nextreg 0x38,0
        ret

; hide the live sprite of the record IX, and flip which one is live / only hide
hk_out_flip:
        push af
        push bc
        push de
        push hl
        call hk_q
        ld a,(hl)
        ld c,a
        xor 1
        ld (hl),a
        jr hk_out_c
hk_out_hide:
        push af
        push bc
        push de
        push hl
        call hk_q
        ld a,(hl)
        ld c,a
hk_out_c:
        ld a,e
        add a,a
neg_hide: or c
        ld b,a
        call hk_hide_slot
        pop hl
        pop de
        pop bc
        pop af
        ret

hk_hide_all:
        push af
        push bc
        push hl
        xor a
        ld b,NSPR
.l:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .l
        ld hl,V_PAR
        ld b,NREC
        xor a
.p:     ld (hl),a
        inc hl
        djnz .p
        ld b,NREC
.m:     ld (hl),a
        inc hl
        inc a
        djnz .m
        pop hl
        pop bc
        pop af
        ret
hooks_end:

; ---- start-up, called once by the stub --------------------------------------------------------------
        ORG 0xD000                              ; not-address: the loader stub's own setup origin, outside game memory
setup:  nextreg 0x43,0x20                       ; sprite palette 0
        nextreg 0x40,0x01                       ; one fixed colour a figure: entry 1 of each 16-block
        nextreg 0x44,0xB6                       ; Jones dark white, 9 bit
        nextreg 0x44,0x01
        nextreg 0x40,0x11
        nextreg 0x41,0xE0                       ; type 1 bright red
        nextreg 0x40,0x21
        nextreg 0x41,0xE3                       ; type 2 bright magenta
        nextreg 0x40,0x31
        nextreg 0x41,0xFF                       ; type 3 white
        nextreg 0x40,0x41
        nextreg 0x41,0xF0                       ; type 4 orange
        nextreg 0x40,0x51
        nextreg 0x41,0x1C                       ; type 5 bright green
        nextreg 0x40,0x61
        nextreg 0x41,0xF6                       ; type 6 pink
        nextreg 0x40,0x71
        nextreg 0x41,0xDF                       ; type 7: not seen (water and spikes: empty patterns, the game's own drawing)
        nextreg 0x4B,0
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a                               ; pattern memory from 0
        ld hl,PATBASE
        ld c,0x5B                               ; not-address: the sprite pattern port
        ld d,NPAT
.u:     ld b,0
        otir
        dec d
        jr nz,.u
        nextreg 0x15,0x01
        ret
setup_end:

        SAVEBIN "aj_hooks.bin",ST,hooks_end-ST
        SAVEBIN "aj_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin, as above

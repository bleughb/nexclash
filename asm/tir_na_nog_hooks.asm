; Tir Na Nog (Gargoyle Games, 48K) - the player, the Sidhe and every object as hardware sprites (games/tir_na_nog.md).
; Every game address is a SITE_* name (docs/sites/tir_na_nog.json); hardware values are HW_* names.
; Each pass the game copies a 34-byte-a-line back buffer to the screen, takes the figures out of the buffer (save-under,
; XOR), moves the world and draws the figures again. The patch:
; - the four figure stores (player loop, the shared plotter's three) are NOP: the buffer keeps the scenery only (the hook
;   puts them back for the few pictures that are part of the land and for the player when he is invisible);
; - e_player / e_object (just before those loops): the figure's picture, made by the build, is sent to pattern slots that
;   are not on show and its sprites are put on a list;
; - e_show (both CALLs of the window copier): waits until the copy can stay ahead of the beam, shows the list, copies. The
;   list stays: a new view is copied twice before its figures are taken out;
; - e_new (after the erase) and e_fill (the buffer emptied for a new view): a new list. Plots between a copy and e_new are
;   the game's erase by XOR and are not listed;
; - e_menu (the options menu clears the screen): all sprites off;
; - e_ground (a redraw, before the view's colours are written) and e_flash (the window's flash): the figures' lines take the ink of
;   the view, their inside and outline its paper, from the bytes the game takes them from: palette entries 1-3, nothing else.
; Hooks are in the alt ROM image at ROM_ORG; the work is in the state page, at slot 0 inside the hooks with interrupts as
; the caller had them (one taken there is deferred: isr, frame). R is kept as the original would have it.
; - e_save / e_load (a saved game is the whole program): the tape carries the game's own bytes, the hooks are put back after.

        DEVICE ZXSPECTRUMNEXT

SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin, outside the game's memory
STATE   EQU 21          ; not-address: state page (8K page), at slot 0 inside the hooks
ROMPG   EQU 0xFF        ; not-address: MMU value for the ROM
FTAB    EQU 0x0800      ; not-address: 256 pointers to the frame records, then the records
STAGE   EQU 0x1C00      ; not-address: 64 listed sprites x 5 attribute bytes
PSITES  EQU 0x1D40      ; not-address: every patched byte: address, the game's byte, the build's; ends with 0
V_SPD   EQU 0x1E00      ; the caller's speed
V_PEND  EQU 0x1E01      ; an interrupt came while the state page was in: the handler is owed
V_DROP  EQU 0x1E02      ; figures left out (no picture, no room)
V_N     EQU 0x1E03      ; sprites on the list (and pattern slots used of the half)
V_SHOWN EQU 0x1E04      ; sprites on show
V_HALF  EQU 0x1E05      ; first pattern slot of the half the list uses (0 / 64)
V_SHALF EQU 0x1E06      ; the half on show
V_ERASE EQU 0x1E07      ; 1 from a copy to the next new list: plots are the game's erase
V_X     EQU 0x1E08      ; 2: the figure's left edge on the screen, signed
V_Y     EQU 0x1E0A      ; its top line
V_MIR   EQU 0x1E0C      ; 0 / 8: mirror bit
V_R     EQU 0x1E0B      ; R in the frame
V_FETCH EQU 0x1E0E      ; what the hook adds to it
V_WID   EQU 0x1E0D      ; the figure's width in pixels
WINTOP  EQU 64          ; not-address: screen line of the buffer's line 0

        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

; What each hook adds to R (below, frame): the fetches of the replaced instructions less the hook's own outside the frame.
D_PLAYER EQU 74
D_OBJECT EQU 74
D_SHOW  EQU 0
D_NEW   EQU 75
D_FILL  EQU 75
D_MENU  EQU 72
D_GROUND EQU 74
D_FLASH EQU 74
D_TAPE1 EQU 76
D_TAPE2 EQU 76
D_TAPE3 EQU 74
D_COPIED EQU 67
D_VIEWED EQU 68

        MACRO FRAME worker,fetches
        call frame
        dw worker
        db (fetches)&0x7F
        ENDM

        ORG 0x386E
; ---- LD IX,(graphic) before the player's loop -> JP e_player ----
e_player:
        FRAME player_make,D_PLAYER
        ld ix,(SITE_LOCAL_PLAYER_GRAPHIC)
        jp SITE_LOCAL_PLAYER_LOOP
; ---- BIT 0,E / JP NZ before the shared plotter's loops -> JP e_object (IX = the record, DE = x in half cells) ----
e_object:
        FRAME object_make,D_OBJECT
        bit 0,e
        jp z,eo_even            ; the same number of fetches on both ways
        jp SITE_LOCAL_OBJECT_SHIFTED
eo_even:
        jp SITE_LOCAL_OBJECT_ALIGNED
; ---- CALL sky -> CALL e_new ----
e_new:  FRAME new_list,D_NEW
        jp SITE_LOCAL_SKY_ENTRY
; ---- CALL empty the buffer -> CALL e_fill ----
e_fill: FRAME new_list,D_FILL
        jp SITE_LOCAL_FILL_ENTRY
; ---- LDIR (the options menu clears the screen) / LD (IY+14),7 -> JP e_menu: he goes when the window has gone, not before ----
e_menu: ld bc,0x0FFF            ; not-address: the picture's upper two thirds, the window's lines among them
        ldir
neg_menu:
        FRAME hide_sprites,D_MENU
        ld bc,0x0B00            ; not-address: the rest of the 0x1AFF
        ldir
        ld (iy+14),7
        jp SITE_LOCAL_MENU_NEXT
; ---- LD A,(inside a cave or hall) -> CALL e_ground: the view's colours for the figures ----
e_ground:
        FRAME ground,D_GROUND
        ld a,(SITE_LOCAL_VIEW_INSIDE)
        ret
; ---- LD HL,the window's colour cells -> CALL e_flash (A = the colours they get) ----
e_flash:
        FRAME flash,D_FLASH
        ld hl,HW_ATTR+8*32
        ret
; ---- CALL save (two places) -> CALL e_save: a saved game holds the game's code, so the tape gets it as the game had it ----
e_save:
neg_tape:
        FRAME sites_old,D_TAPE1
        call SITE_LOCAL_ROM_SAVE
        FRAME sites_new,D_TAPE2
        jp SITE_LOCAL_SAVE_AFTER
; ---- CALL LD-BYTES -> CALL e_load: what came back has no hooks ----
e_load: call SITE_LOCAL_ROM_LOAD
neg_load:
        FRAME sites_new,D_TAPE3
        ret
; ---- CALL copier -> CALL e_show (a pass) / e_view (a new view): the sprites, then the copy at 28 MHz ----
; At 3.5 MHz the copy ends at line 143 (contended memory): the beam passes it near the window's foot, and the last lines are a
; frame old beside the sprites. At 28 MHz it is far ahead. A pass then waits until line 129 (the original goes on at 143; the 14
; lines are the time the other hooks take later in the pass): the hills and the sky are drawn on the screen itself, and drawn
; much earlier the beam would cut them.
        MACRO SHOWCOPY
        push af                 ; show leaves the caller's speed here (in A's place)
        FRAME show,D_SHOW       ; stays at 28 MHz after it
        call SITE_COPIER_ENTRY
        ex (sp),hl              ; H = the caller's speed; HL is kept in its place
        push af
        ld a,r
        ld l,a
        ENDM
        MACRO SPEEDBACK fetches ; the caller's speed; R = L plus fetches, bit 7 kept
        ld a,h
        nextreg 0x07,a
        ld a,l
        add a,(fetches)&0x7F
        xor l
        and 0x7F
        xor l
        ld r,a
        pop af
        pop hl
        ret
        ENDM
e_view: SHOWCOPY
        SPEEDBACK D_VIEWED
e_show: SHOWCOPY
        push bc
        push de
        ld de,0x2000            ; not-address: a machine without a line counter: go on after a frame or so
es_wait:
        dec de
        ld a,d
        or e
        jr z,es_go
        ld bc,0x243B            ; not-address: NextREG select
        push bc
        ld a,0x1F               ; the low byte first
        out (c),a
        inc b
        in a,(c)
        pop bc
        push af
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        rra
        pop bc                  ; B = the low byte
        jr c,es_wait
        ld a,b
        cp 129
neg_early:
        jr c,es_wait
        cp 248
        jr nc,es_wait
es_go:  pop de
        pop bc
        SPEEDBACK D_COPIED

; frame: CALL frame / DW worker / DB fetches: the worker runs in the state page at 28 MHz, interrupts as the caller had them
; (one taken there is noted and its handler run at the end); every register as it was. R is given back as the original would
; have it (card patch.preserve-r): what it was at the LD A,R here plus the hook's constant. Every path before that LD A,R has
; the same number of fetches, and so has every path after the LD R,A. The verifier compares R at every hook.
; In the worker: SP + 6 the caller's DE, SP + 15 the high byte of the word on the stack before the CALL frame.
frame:  ex (sp),hl
        push af
        push bc
        push de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld c,(hl)
        inc hl
        push hl
        ld a,i                  ; HLIB_IFF_DI with the second read 38 T later: P/V 0 can be an interrupt accepted
        jp pe,fr_sure           ; at the end of the first read; the read after it is past that window
        ex (sp),hl
        ex (sp),hl
        ld a,i
        jp fr_known
fr_sure:
        REPT 5                  ; as many fetches as the other way
        nop
        ENDR
fr_known:
        di
        push af
        nextreg HW_NR_MMU0,STATE
        HLIB_SPEED_IN V_SPD
        ld a,r
        ld (V_R),a
        ld a,c
        ld (V_FETCH),a
        xor a
        ld (V_PEND),a
        ex de,hl
        pop af
        push af
        HLIB_IFF_EI
        call fr_worker
        di
        HLIB_SPEED_OUT_A V_SPD
        ld a,(V_R)
        ld l,a
        ld a,(V_FETCH)
        add a,l
        xor l
        and 0x7F                ; bit 7 of R changes by LD R,A only
        xor l
        ld h,a
        ld a,(V_PEND)
        ld l,a
        nextreg HW_NR_MMU0,ROMPG
        ld a,h
        ld r,a                  ; from here every way out has the same fetches, a handler's own on top as in the original
        pop af
        jp po,fr_off            ; interrupts were off: stay off
        dec l
        jr nz,fr_on             ; none owed: EI
        rst 0x38                ; the owed handler (ends with EI); the RST is the fetch of the interrupt itself
        jr fr_out
fr_off: nop
        nop
        jr fr_out
fr_on:  ei
fr_out: pop hl
        pop de
        pop bc
        pop af
        ex (sp),hl
        ret
fr_worker:
        jp (hl)
rom_end:

; ---- the state page ----
        ORG 0
        ds 0x38
; isr: an IM 1 interrupt while the state page is in: noted for frame; interrupts stay off until then
isr:    push af
        ld a,1
neg_isr:
        ld (V_PEND),a
        pop af
        ret

; player_make: his place never changes: the buffer's row 3, column 14 (two bytes wide: 15); the sword frame row 11, column 13
player_make:
neg_player:
        ld hl,112
        ld de,WINTOP+3
        ld a,(SITE_LOCAL_PLAYER_FRAME)
        cp 20
        jr nz,pm_w
        ld hl,104
        ld e,WINTOP+11
pm_w:     ld b,a
        ld a,(SITE_LOCAL_PLAYER_GRAPHIC+3)      ; bytes a line
        cp 2
        jr nz,pm_p
        ld l,120
pm_p:     ld (V_X),hl
        ld a,e
        ld (V_Y),a
        ld a,(SITE_LOCAL_PLAYER_CLOAKOP)        ; 0: the torc makes him invisible: the original only clears his shape
        or a
neg_seen:
        ld a,0
        jr nz,pm_seen
        ld a,0x77               ; not-address: LD (HL),A
pm_seen:  ld (SITE_PLOTTER_WRITE),a
        or a
neg_cloak:
        ret nz                  ; no sprite: the game clears the shape in the buffer
        ld a,b
        jr figure

; object_make: IX = the record, DE = x in half cells, signed
; A picture that is part of the land (the eyes that move in a drawn face, falling water) is not a sprite: the plotter's three
; stores are put back for it, for its erase too, and it is drawn into the buffer as in the original.
object_make:
        ld a,(ix+11)
        ld l,a
        ld h,0
        add hl,hl
        ld bc,FTAB
        add hl,bc
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld a,h
        or a
        jr z,om_land            ; no picture made for it: as the original
        bit 0,(hl)
neg_sprite:
        jr z,om_sprite
om_land:  ld a,0x77             ; not-address: LD (HL),A
        ld (SITE_LOCAL_OBJECT_STORE0),a
        ld a,0x12               ; not-address: LD (DE),A
neg_land:
        jr om_set
om_sprite:
        xor a
        ld (SITE_LOCAL_OBJECT_STORE0),a
om_set:   ld (SITE_LOCAL_OBJECT_STORE1),a
        ld (SITE_LOCAL_OBJECT_STORE2),a
        or a
        ret nz
        ld a,(V_ERASE)
        or a
        ret nz
        ld hl,6                 ; not-address: the caller's DE
        add hl,sp
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        add hl,hl
        add hl,hl
        ld (V_X),hl
        ld a,(ix+9)
        add a,WINTOP
        ld (V_Y),a
        ld a,(ix+11)
; figure: A = frame number, V_X, V_Y -> its patterns in the free half, its sprites on the list
figure: ld c,a
        ld b,0
        ld hl,FTAB
        add hl,bc
        add hl,bc
        ld e,(hl)
        inc hl
        ld d,(hl)               ; the record: facing, width, sprites, page, address, then x + 1, y + 1 of each sprite
        ld a,d
        or a
        jr z,fg_drop
        ld hl,SITE_GFX_TABLE+3
        add hl,bc
        add hl,bc
        add hl,bc
        add hl,bc
        ld a,(de)
        xor (hl)                ; the game turns its pictures round in place: bit 7 says which way this one faces now
        rlca
        and 1
        rlca
        rlca
        rlca
        ld (V_MIR),a
        ex de,hl
        inc hl
        ld a,(hl)
        ld (V_WID),a
        inc hl
        ld a,(V_N)
        add a,(hl)
        cp 65
        jr c,fg_fits
fg_drop:  ld hl,V_DROP
        inc (hl)
        ret nz
        dec (hl)
        ret
fg_fits:  ld a,(hl)
        or a
        ret z                   ; an empty picture
        ld d,a                  ; D = sprites
        inc hl
        ld a,(hl)
        nextreg HW_NR_MMU0+1,a
        inc hl
        ld a,(V_HALF)
        ld e,a
        ld a,(V_N)
        add a,e
        ld e,a                  ; E = the first pattern slot
        srl a
        jr nc,fg_even
        or 0x80
fg_even:  ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(hl)
        inc hl
        push hl
        ld h,(hl)
        ld l,a
        ld a,d
        ld c,0x5B               ; not-address: the pattern port
fg_send:  ld b,128
neg_send:
        otir
        dec a
        jr nz,fg_send
        nextreg HW_NR_MMU0+1,ROMPG
        pop hl
        inc hl                  ; the first sprite's x + 1, y + 1
        push hl
        ld a,(V_N)
        ld l,a
        ld h,0
        ld b,h
        ld c,l
        add hl,hl
        add hl,hl
        add hl,bc
        ld bc,STAGE
        add hl,bc
        ex (sp),hl              ; HL = the record, (SP) = the list's next entry
fg_one:   ld a,(V_MIR)
        or a
        ld a,(hl)
        jr z,fg_plain
neg_mirror:
        ld a,(V_WID)            ; mirrored: width - x - 16, so + 1 is width - (x + 1) - 14
        sub (hl)
        sub 14
fg_plain: inc hl
        ld c,(hl)               ; y + 1
        inc hl
        ex (sp),hl
        push de
        ex de,hl                ; DE = the list
        ld l,a                  ; A = x + 1 in the figure, -15 to 127, signed
        rlca
        sbc a,a
        ld h,a
        push bc
        ld bc,(V_X)
        add hl,bc
        ld bc,31
        add hl,bc               ; + 32 - 1
        pop bc
        ld a,l
        ld (de),a
        inc de
        ld a,(V_Y)
        add a,c
        add a,31
        ld (de),a
        inc de
        ld a,h
        and 1
        ld l,a
        ld a,(V_MIR)            ; palette offset 0
        or l
        ld (de),a
        inc de
        ex de,hl
        pop de
        ld a,e
        srl a
        or 0xC0
        ld (hl),a
        inc hl
        ld a,e
        and 1
        rrca
        rrca
        or 0x80
        ld (hl),a
        inc hl
        inc e
        ex (sp),hl
        push hl
        ld hl,V_N
        inc (hl)
        pop hl
        dec d
        jr nz,fg_one
        pop hl
        ret

; show: the copy that follows takes about 25 screen lines at 28 MHz, from the top of the window (lines 64-127) down. Started
; anywhere but in lines 34-127 the beam is not in the window while it runs, and sprites and picture change in the same frame. A
; pass starts at line 254 by itself; a new view is ready at any line and waits for the window to have been shown.
show:   ld hl,0x2000            ; not-address: a machine without a line counter: go on after a frame or so
sh_wait:  ld bc,0x243B            ; not-address: NextREG select
        ld a,0x1F               ; the low byte first: read the other way round, line 311 going to 0 looks like 256
        out (c),a
        inc b
        in e,(c)
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        rra
        jr c,sh_go              ; 256-311
        ld a,e
        sub 34
        cp 128-34
        jr nc,sh_go             ; 128-255, 0-33
sh_more:  dec hl
        ld a,h
        or l
neg_wait:
        jr nz,sh_wait
sh_go:    ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(V_N)
neg_show:
        or a
        jr z,sh_rest
        ld hl,STAGE
        ld c,0x57               ; not-address: the sprite attribute port
        ld d,a
sh_s:     ld b,5
        otir
        dec d
        jr nz,sh_s
sh_rest:  ld a,(V_N)
        ld e,a
        call off
        ld a,e
        ld (V_SHOWN),a
        ld a,(V_HALF)
        ld (V_SHALF),a
        ld a,1
        ld (V_ERASE),a
        ld hl,15                ; not-address: the word pushed before CALL frame, its high byte
        add hl,sp
        ld a,(V_SPD)
        ld (hl),a
        ld a,3
        ld (V_SPD),a
        ret
; off: the sprites from E up to the last shown one off (the attribute pointer stands at E)
off:    ld a,(V_SHOWN)
        sub e
        ret c
        ret z
        ld b,a
        ld c,0x57               ; not-address: the sprite attribute port
        xor a
of_o:     out (c),a
        out (c),a
        out (c),a
        out (c),a
        djnz of_o
        ret

; ground / flash: the figures are drawn in lines of the view's ink on its paper: entry 1 the lines, 2 the inside, 3 the outline
flash:  ld hl,11                ; not-address: the caller's A
        add hl,sp
        ld a,(hl)
        jr gr_set
ground: ld a,(SITE_LOCAL_VIEW_INSIDE)
        or a
        ld a,0x30               ; not-address: the open land: black on yellow, a constant in the game too
        jr z,gr_set
        ld a,(SITE_LOCAL_VIEW_COLOUR)
gr_set: ld c,a
        and 7
        call gr_rgb
        nextreg 0x40,1
        nextreg 0x41,a
        ld a,c
        rrca
        rrca
        rrca
        and 7
        call gr_rgb
        nextreg 0x41,a
        nextreg 0x41,a
        ret
gr_rgb: bit 6,c                 ; colour A of the view, bright as its cells are -> RRRGGGBB
        jr z,gr_dim
        add a,8
gr_dim: ld hl,view_rgb
        add a,l
        ld l,a
        ld a,(hl)
        ret
view_rgb:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6,0x00,0x03,0xE0,0xE7,0x1C,0x1F,0xFC,0xFF
        ASSERT high view_rgb == high (view_rgb+15)

; hide_sprites: every sprite off, nothing listed
hide_sprites:   ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld e,a
        call off
        xor a
        ld (V_SHOWN),a
; new_list: an empty list, its patterns in the half that is not on show
new_list:
        xor a
        ld (V_N),a
        ld (V_ERASE),a
        ld a,(V_SHALF)
neg_half:
        xor 64
        ld (V_HALF),a
        ret
fr_nothing:
        ret                     ; a worker that does nothing (the verifier's broken builds)
; sites_old / sites_new: the game's own bytes / the build's at every patched address
sites_old:
        ld bc,2
        jr sites
sites_new:
        ld bc,3
sites:  ld hl,PSITES
si_one: ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        or a
        ret z                   ; the end of the list
        dec hl
        push hl
        add hl,bc
        ld a,(hl)
        ld (de),a
        pop hl
        inc hl
        inc hl
        inc hl
        inc hl
        jr si_one
page_end:

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours
        ld b,16
.c:     ld a,(hl)
        nextreg 0x41,a
        inc hl
        djnz .c
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2          ; sprites only inside the play window
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,WINTOP
        nextreg 0x19,WINTOP+63
neg_depth:
        nextreg 0x15,0x01       ; sprites on, S over L over U, sprite 127 on top: later drawn in front
        ret
colours:                        ; RRRGGGBB, filled by the build: 0 see-through, 1 lines, 2 inside, 3 outline (ground), 4-15 for painting
        ds 16
setup_end:

        SAVEBIN "tir_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "tir_page.bin",0,page_end
        SAVEBIN "tir_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

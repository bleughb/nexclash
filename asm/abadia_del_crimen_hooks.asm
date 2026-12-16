; La Abadia del Crimen (Opera Soft, 1988, 128K): ENHANCED COLOURS, FULL COLOUR test build (2026-12-09, owner: "why
; arent you giving me the whole colour enhanced?"). The play window is Layer 2 (256 x 160, a byte a pixel, the screen
; colour plane pages 40-45 laid out y x 256 + x) in front of the ULA: every pixel's colour follows the game's own
; drawing. A buffer tile (8DAA) writes its painted colours (pages TT_PAGE) into the buffer colour plane where its mask is
; clear, a figure byte its table colours (fcol), the buffer clear and the lamp's darkness the paper; each copied row
; carries its colours to Layer 2 (col_rect); a room drawn straight onto the screen (the window clear, then 8D88 for each
; tile from 8D6B / 8D72) does the same in Layer 2. No sprites. The owner planes are kept as before (the verifier's).
; The text line and the panel below the window stay the ULA's (Layer 2 is clipped to the window).
;
; The sprite build's header follows (its sprite pass is gone from this file).
; La Abadia del Crimen (Opera Soft, 1988, 128K): the figures as hardware sprites.
;
; The game shows bank 7's screen and composes every sprite record's rectangle in a buffer (0xB600..): scenery tile
; layers and figures back to front, by depth, then the tiles in front; the rectangle is then copied to the screen.
; One ink, one paper: nothing in the picture says which pixel is a monk's and which a column's.
;
; Here every game byte stays the original's and the screen keeps every write. Beside the buffer there is one owner
; bit for each of its bits (the data page, 0x1800 + buffer address - 0xB600): the buffer clear clears it, a tile's
; opaque bits clear it, a figure's opaque bits set it. The copy carries each row's owner bits to a plane laid out
; like the screen (the data page, 0x0000-0x17FF), and every 16 x 16 screen cell the copy touched is then looked at:
; a cell with owned pixels gets a sprite from the pool whose pattern is those pixels (ink where the screen bit is
; set, paper where it is clear, transparent where the pixel is not a figure's), a cell with none gives its sprite
; back. The sprites sit in front of the screen and show what is under them, in the figures' own colours.
;
; The update (0x875F to its RET at 0x879A) runs at 28 MHz; its time is given back at the end (to come: the pace
; window). Memory: code and state in page CODE_PAGE at 0x2000 and the two planes in page DATA_PAGE at 0x0000, both
; mapped only inside a hook body; the game never reads or runs the ROM, selects ROM 1 only, and its interrupt
; handler touches neither slot. The veneers are in the ROM the game sees and in the code page, the same bytes.
        DEVICE ZXSPECTRUMNEXT
CODE_PAGE EQU 24
DATA_PAGE EQU 26
BACKUP_PAGE EQU 27              ; the in-game menu's copy of the screen
ART_PAGE EQU 28                 ; the menu's two pictures, at slot 0 while the menu is up (the engine writes them)
FRONT_PAGE EQU 56               ; the front end's code and text (abadia_front.inc; its 16K bank 28 also holds the picture)
MENU_KEY_MASK EQU 0x1F          ; 1 back, 2 options, 3 and 4 the trainers, 5 redefine keys
HOME_ART EQU 0x0000
OPTIONS_ART EQU 0x1000
REDEF_TEXT EQU 0x1C00           ; in the pictures' page (slot 0 in the menu): the redefine prompts, 4 x 21 bytes (20
REDEF_ENTER EQU REDEF_TEXT + 84 ; characters and 0), then the names of ENTER and SPACE (7 characters and 0 each), in
REDEF_SPACE EQU REDEF_TEXT + 92 ; the build's language (nexclash/abadia_del_crimen.py REDEFINE)
REDEF_FONT EQU 0x1D00           ; and their glyphs, 8 bytes each from space to 0x7F (the build's: the shared menu font,
                                ; or the Russian game font's letters: abadia_del_crimen_ru.FONT)
T_OBEY  EQU SITE_LOCAL_TRAINER_OBEDIENCE              ; Infinite obedience: LD (682F),A / LD A,(682F)
T_DAYS  EQU SITE_LOCAL_TRAINER_DAYS              ; Infinite days: INC A / NOP
NSPR    EQU 64                  ; sprites, and 8-bit patterns (the Enhanced colours), in the pool
; Enhanced colours: the figures' painted colours (nexclash/abadia_del_crimen.py fills the pages)
CT_PAGE EQU 30                  ; 8 pages: four colours for each byte of bank 4 (as the game reads it at 0xC000): its
                                ; opaque pixels' painted colours (palette 3 up), or 2 its ink, 1 its paper
BC_PAGE EQU 38                  ; 2 pages: a colour for each pixel of the sprite buffers ((address - BUF) x 8 + bit)
SC_PAGE EQU 40                  ; 6 pages: Layer 2 (16K banks 20-22): a colour for each screen pixel, y x 256 + x
TT_PAGE EQU 46                  ; 4 pages: the scenery tiles' painted colours: tile t at page TT_PAGE + t / 64, offset
                                ; (t & 63) x 128, 16 a row (an opaque pixel's colour; the rest unused)
PAPER   EQU 1                   ; the palette's window paper (blue) and ink (yellow): an unpainted pixel's colours
INK     EQU 2
L2_BANK EQU SC_PAGE / 2
; whole-room pictures (2026-12-10, owner: paint each room whole): the room's picture unpacked into 5 pages PR_PAGE
; (y x 256 + x, Layer 2's own layout for its first 160 lines). The packed pictures are the .nex's tail, read from the
; card as a room is entered (sd_room: a 1MB Next too; owner 2026-12-10: "fully accessible to everyone"); PIC_DIR_PAGE
; holds their directory: 128 rooms x (offset in the tail: 3 bytes, packed length: 2, each of 5 strips' address in the
; read buffers at slots 6-7: 2, 0 = paper), each room's strips one after another (zx0, 32 lines each)
PR_PAGE EQU 84                  ; 16K banks 42-44 (pages 84-88)
PIC_DIR_PAGE EQU 90             ; 16K bank 45 (46 and 47 hold the ROMs' sources: z80tonex)
BUF0    EQU 78                  ; the read buffers: a room's packed strips (14,472 bytes at most), BUF0 then BUF1
BUF1    EQU 79
SD_PAGE EQU 80                  ; the card's read routine (sd_room) and its stack, at slot 7 while it runs
PIC_PAL EQU 0x0780              ; in PIC_DIR_PAGE after the directory: Layer 2's 256 colours by day, then at night (9-bit
                                ; pairs, 512 bytes each)
TRANSP  EQU 0xE3                ; Layer 2's global transparency colour: no palette entry has it (the engine checks)
G_STILE EQU SITE_LOCAL_ROOM_TILEDRAW    ; the game's tile onto the screen: A the tile, DE its first screen byte
G_DOWN  EQU SITE_LOCAL_PANEL_DOWN ; the game's next screen line (HL), which the panel's writers call after each row
G_PAGED EQU SITE_LOCAL_PAGED_BANK ; the game's note of the bank it has paged at 0xC000
HUD_PAGE EQU 91                 ; the painted panel's page (2026-12-10): its code at 0 (slot 0 while it runs), its rows
HUD_L2  EQU SC_PAGE + 5         ; Layer 2's lines 160-191: the panel (slot 7 while it is repainted)
HUD_ROW EQU 0x0000              ; HUD_PAGE's entry for a writer's row (hudrow_body); the painted panel itself is in
                                ; Layer 2's banks from the start (the build draws it, with the start's drawn bytes)
NCELL   EQU 160                 ; 16 x 10 cells of 16 x 16 in the 256 x 160 window
OWN_HI  EQU HIGH (SITE_BUFFER_BASE - (HW_ATTR - HW_SCREEN)) ; buffer address - (this)00: its owner byte in the data page (after the 6,144-byte screen plane)
BUF_HI_LO EQU HIGH SITE_BUFFER_BASE   ; the sprite buffers' first and last page
BUF_HI_HI EQU HIGH (SITE_BUFFER_BASE + SITE_BUFFER_SIZE)

G_BANK4 EQU SITE_LOCAL_BANK4              ; the game's "bank 4 at 0xC000"
G_BANK7 EQU SITE_LOCAL_BANK7              ; "bank 7 at 0xC000"
G_COPY  EQU SITE_COPIER_ENTRY              ; copy one record's buffer to the screen
G_STRIDE EQU SITE_LOCAL_TILE_STEP+1             ; tile drawer's operand: bytes from a row's second byte to the next row
G_CNT   EQU SITE_LOCAL_COPY_COUNT+1              ; copy's operand: bytes a row
G_P4HI  EQU 9                   ; bank 4's upper half: slot 7's page while the figure loop runs (it reads bank 4)

UPD_K   EQU 104                 ; the update's original time for each unit of its 28 MHz time, x 16 (to be measured)
NPEND   EQU 32                  ; cells one copy can change (a 48 x 56 rectangle off the 16 x 16 grid: 4 x 5 = 20)
; the small hooks' own time inside the update's window, each kind's in 1/16 lines x UPD_K / 16 (measured: the window's
; wait would count it UPD_K / 16 times; the update's end takes it out)
C_BYTE  EQU 64                  ; 168.2 T with its colours (fcol) and its reading every TICK_B (the replay's mean over
C_BYTEQ EQU 52                  ; 15,000 runs): 76.7 sixteenths, as 64 and 52 quarters (one sixteenth a byte is 2.7%
                                ; of the pace: about 400 bytes an update, each x 6.5)
C_TILE  EQU 120                 ; the sprite build's tile hook: 263 T, its reading every TICK_N in it (measured)
C_TILE2 EQU 255                 ; full colour: its colours as well (LDIX rows): 1,414 T a tile, 645 sixteenths in all
C_TILE3 EQU 255                 ; at the sprite build's 2.19 T a sixteenth (its byte 168.2 T = 76.7, tile 263 = 120,
C_TILE4 EQU 645 - C_TILE - C_TILE2 - C_TILE3   ; row 110 = 50); credited 120 + 255 + 255 + 15 (byte-wide times)
C_ROW   EQU 50                  ; a copied row: 110 T and 3.23 T a byte (measured, 1 to 32 bytes; the colours are
                                ; copied in copy_post's nest window)
C_ROWB  EQU 94                  ; its bytes: 1.47 sixteenths each, in 1/64 (credited >> 6)
C_DARK  EQU 68                  ; the sprite build's: 150 T, one block of the darkness, its reading every TICK_N in it
C_DARK2 EQU 169                 ; full colour: its 4 bytes' cleared pixels the paper as well (in the library, from frame
                                ; 239,000, with the tile credit 576: 120 +37.2%, 205 -0.4%, 246 -18.1%; with 645: 205 -15.9%,
                                ; so 169)
; the buffer clear and the darkness fills move as many owner bytes as the game's own fill moves buffer bytes: their
; time is in nest windows (hlib_nest_*), exact whatever the length
TICK_B  EQU 32                  ; the figure hook's reading: every TICK_B-th byte (about 5,400 T apart at most)
TICK_N  EQU 8                   ; the tile and darkness hooks bring the window up to date every TICK_N runs: one late
                                ; update ran them for 545 lines (lamp-lit library) with no other reading, and a reading
                                ; more than a frame after the last loses that frame (hlib_since allows one wrap)
; R: each hook leaves it as the original's own instructions there would (card patch.preserve-r; measured, hooklib.r_check)
R_IN    EQU 116
R_OUT   EQU 114
R_CLR   EQU 116
R_TILE  EQU 115
R_BYTE  EQU 116
R_PRE   EQU 116
R_ROW   EQU 116
R_POST  EQU 118
R_FILL  EQU 116
R_AND   EQU 116
R_HIDE  EQU 116
R_MIRROR EQU 116
R_STILE EQU 117
R_KEY   EQU 118
R_ATTR  EQU 115
R_HUD   EQU 115
KEYTAB  EQU SITE_LOCAL_KEY_TABLE   ; the game's key table (an Amstrad key number's Spectrum key)
K_FWD   EQU 0x45                ; the Amstrad key numbers whose Spectrum keys are the actions' (a redefined key follows)
K_LEFT  EQU 0x25
K_RIGHT EQU 0x24
K_ADSO  EQU 0x47
K_SPACE EQU 0x2F
HLIB_V_R EQU v_r
HLIB_V_PACE EQU v_pace
HLIB_PACE_NL EQU 311
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "pause/shortcut.inc"
        ORG 0x2000
page:
        INCLUDE "lib/hlib_r.asm"
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_pace.asm"

; R_SET n: R at the hook's exit = R at its entry + n (bit 7 kept). AF lost.
        MACRO R_SET n
        ld a,(n) & 0x7F
        call hlib_r_set
        ENDM

; ---------------------------------------------------------------- 879B / 8796: the update's two ends
; 879B is where the update goes on once it has found a record to draw (its sort comes back there for every pass, and
; the update itself for every round); 8796 is its one way out. An update with nothing to draw opens no window.
; The game's own update runs at 28 MHz inside a pace window; the wait at the end, at the caller's clock, makes it last
; what it would have. The hooks inside it that do real work (copy_post) take their time out of the window.
upd_open:
        HLIB_R_IN
        push af
        ld a,(v_open)
        or a
        jr nz,.x                ; the sort's next pass, or the update's next round: the same window
        inc a
        ld (v_open),a
        push bc
        push de
        push hl
        HLIB_SPEED_IN v_speed
        call hlib_pace_open
        ld hl,0
        ld (v_nbyte),hl
        ld (v_ntile),hl
        ld (v_nrow),hl
        ld (v_ndark),hl
        ld (v_nrowb),hl
        pop hl
        pop de
        pop bc
.x:
!neg_rin:
        R_SET R_IN
        pop af
        HLIB_R_OUT
        ret
upd_close:
        HLIB_R_IN
        push af
        ld a,(v_open)
        or a
        jr z,.x                 ; nothing was drawn: no window
        xor a
        ld (v_open),a
        push bc
        push de
        push hl
        call hlib_pace_tick     ; the window's lines so far
        ld de,(HLIB_V_PACE + 2)
        ld a,UPD_K
        call mul24              ; C:HL = the original's time, sixteenths: 24 bits, as hlib_pace_waitk's 16 saturate at
        ld (v_tgt),hl           ; 4,096 lines and a late update's window (hooks and all) came near it
        ld a,c
        ld (v_tgt+2),a
!neg_debt:
        call credit             ; less the small hooks' time, by their counts
!neg_spd:
        HLIB_SPEED_OUT v_speed
!neg_wait:
        call wait_long
        pop hl
        pop de
        pop bc
.x:     ld a,(v_start)
        or a
        jr nz,.st               ; the game's first update: the start menu
        pause_chord .k          ; G and H: the in-game menu (interrupts are off here)
!neg_pz: call pz_menu
.k:     R_SET R_OUT
        pop af
        HLIB_R_OUT
        ret
.st:    xor a
        ld (v_start),a
!neg_start:
        call fe_menu            ; the front end: the story, the title screen, the controls (abadia_front.inc)
        jr .k

; mul24: C:HL = DE x A. AF, B lost.
mul24:  ld hl,0
        ld c,l
        ld b,8
.l:     add hl,hl
        rl c
        rla
        jr nc,.n
        add hl,de
        jr nc,.n
        inc c
.n:     djnz .l
        ret

; credit: the target (v_tgt, 24 bits) less each small hook kind's count x its time; 0 if they come to more. AF, BC,
; DE, HL lost.
credit: ld hl,credits
.l:     ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,d
        or e
        ret z
        ld a,(hl)               ; its time a run
        inc hl
        ld b,(hl)               ; >> this
        inc hl
        push hl
        push bc
        ex de,hl
        ld e,(hl)
        inc hl
        ld d,(hl)               ; DE = the kind's count
        call mul24
        pop af
        or a
        jr z,.s
.sh:    srl c
        rr h
        rr l
        dec a
        jr nz,.sh
.s:     ex de,hl
        ld hl,(v_tgt)
        or a
        sbc hl,de
        ld (v_tgt),hl
        ld a,(v_tgt+2)
        sbc a,c
        ld (v_tgt+2),a
        pop hl
        jr nc,.l
        ld hl,0
        ld (v_tgt),hl
        xor a
        ld (v_tgt+2),a
        ret
credits:                        ; the count, its time a run (sixteenths), the product's shift
        dw v_nbyte
        db C_BYTE,0
        dw v_nbyte
        db C_BYTEQ,2
        dw v_ntile
        db C_TILE,0
        dw v_ntile
        db C_TILE2,0
        dw v_ntile
        db C_TILE3,0
        dw v_ntile
        db C_TILE4,0
        dw v_nrow
        db C_ROW,0
        dw v_nrowb
        db C_ROWB,6
        dw v_ndark
        db C_DARK,0
        dw v_ndark
        db C_DARK2,0
        dw 0

; wait_long: the wait for v_tgt (sixteenths) in waits of at most WCHUNK (hlib_pace_wait's target is 16 bits): the first
; in the update's window, each further one in a window opened for it. AF, BC, DE, HL lost.
WCHUNK  EQU 0xF000                ; not-address: a wait's most sixteenths (hlib_pace_wait's target is 16 bits)
wait_long:
        ld hl,(v_tgt)
        ld a,(v_tgt+2)
        ld c,a
.l:     ld a,c
        or a
        jr nz,.ch
        ld a,(v_speed)
        jp hlib_pace_wait
.ch:    push bc
        push hl
        ld hl,WCHUNK
        ld a,(v_speed)
        call hlib_pace_wait
        call hlib_pace_open
        pop hl
        pop bc
        ld de,WCHUNK
        or a
        sbc hl,de
        jr nc,.l
        dec c
        jr .l

; tick_n: every TICK_N-th call, the window's elapsed lines brought up to now (hlib_pace_tick). AF, BC, DE, HL lost.
tick_n: ld hl,v_tickc
        dec (hl)
        ret nz
        ld (hl),TICK_N
        jp hlib_pace_tick

; ---------------------------------------------------------------- 886A: the buffer is cleared
; DE = its first byte, BC = its length. Every register kept.
clr_body:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        call hlib_nest_open     ; its time is the hook's, not the original's
        pop hl
        pop de
        pop bc
        push bc
        push de
        push hl
        ld a,d
        sub OWN_HI
        ld h,a
        ld l,e
        nextreg 0x50,DATA_PAGE
        ld (hl),0
        dec bc
        ld a,b
        or c
        jr z,.x
        ld d,h
        ld e,l
        inc de
        ldir
.x:     nextreg 0x50,255
        pop hl
        pop de
        pop bc
        push bc
        push de
        push hl
        ld a,PAPER
        ld (c_bv),a
        call bcfill             ; and their colours the paper
        xor a
        call hlib_nest_close
        R_SET R_CLR
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ret

; ---------------------------------------------------------------- 8DAA: a tile into the buffer
; A = the tile, DE' = its first buffer byte. Its eight rows of two mask bytes clear the owners. Every register kept.
tile_body:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        call tick_n
        ld hl,7
        add hl,sp
        ld a,(hl)               ; the tile, back from its push (A above F)
        ld (c_tt),a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,0xE0
        ld h,a                  ; mask, ink, mask, ink for each row
        exx
        push de
        exx
        pop de
        ld a,d
        cp BUF_HI_LO
        jr c,.x
        cp BUF_HI_HI
        jr nc,.x
        push hl
        push de                 ; its data and first buffer byte: its colours after its owners
        sub OWN_HI
        ld d,a
        ld a,(G_STRIDE)
        ld c,a
        nextreg 0x50,DATA_PAGE
        ld b,8
.r:     ld a,(de)
        and (hl)
        ld (de),a
        inc hl
        inc hl
        inc de
        ld a,(de)
        and (hl)
        ld (de),a
        inc hl
        inc hl
        ld a,c
        add a,e
        ld e,a
        jr nc,.k
        inc d
.k:     djnz .r
        nextreg 0x50,255
        pop de
        pop hl
        call tcol
        ld hl,(v_ntile)
        inc hl
        ld (v_ntile),hl
.x:
!neg_rt: R_SET R_TILE
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ret

; ---------------------------------------------------------------- 898C: a figure's byte into the buffer
; DE = the buffer byte, C' = the AND mask (the other nibble's bits already 1). A and F are the site's to lose.
byte_body:
        HLIB_R_IN
        push bc
        push hl
        exx
        ld a,c
        exx
!neg_byte:
        cpl
        ld c,a                  ; the opaque bits
        ld a,d
        cp BUF_HI_LO
        jr c,.x
        cp BUF_HI_HI
        jr nc,.x
        sub OWN_HI
        ld h,a
        ld l,e
        nextreg 0x50,DATA_PAGE
        ld a,(hl)
        or c
        ld (hl),a
        nextreg 0x50,255
        pop hl                  ; the source byte (the game's HL)
        push hl
        call fcol
        ld hl,(v_nbyte)
        inc hl
        ld (v_nbyte),hl
        ld hl,v_tickb           ; every TICK_B-th byte the window brought up to now: with its colours a figure's
        dec (hl)                ; bytes can run for more than a frame between the tile hooks' readings
        jr nz,.x
        ld (hl),TICK_B
        push de
        call hlib_pace_tick
        pop de
.x:     R_SET R_BYTE
        pop hl
        pop bc
        HLIB_R_OUT
        ret

; ---------------------------------------------------------------- 89DE, 8A2B: the lamp's darkness, filled above and below
; HL = the first byte, BC = how many follow it: black, nobody's. Every register kept.
dfill_body:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        ld a,h
        cp BUF_HI_LO
        jr c,.x
        cp BUF_HI_HI
        jr nc,.x
        sub OWN_HI
        ld h,a
        push hl
        push bc
        call hlib_nest_open     ; the owners' fill matches the game's own: its time is the hook's, not the original's
        pop bc
        pop hl
        push hl
        ex de,hl
        ld hl,0x1FFF
        or a
        sbc hl,de               ; owner bytes after this one
        ld a,h
        cp b
        jr c,.c
        jr nz,.k
        ld a,l
        cp c
        jr nc,.k
.c:     ld b,h
        ld c,l
.k:     pop hl
        nextreg 0x50,DATA_PAGE
        ld (hl),0
        ld a,b
        or c
        jr z,.d
        ld d,h
        ld e,l
        inc de
        ldir
.d:     nextreg 0x50,255
        ld hl,0                 ; the colours: the entry HL and BC + 1 bytes, to the buffers' end at most
        add hl,sp
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        inc hl
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc bc
        ld hl,SITE_BUFFER_BASE + SITE_BUFFER_SIZE
        or a
        sbc hl,de
        push hl
        or a
        sbc hl,bc
        pop hl
        jr nc,.cf
        ld b,h
        ld c,l
.cf:    ld a,(v_dark)           ; the darkness: the paper, or black with the pictures
        ld (c_bv),a
        call bcfill
        xor a
        call hlib_nest_close
.x:     R_SET R_FILL
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ret

; 8A4D: the darkness, one block of 4 x 4 pixels: C = the AND mask for IX+0, +10, +20, +30. Every register kept.
dand_body:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        ld hl,(v_ndark)
        inc hl
        ld (v_ndark),hl
        call tick_n
        ld hl,4
        add hl,sp
        ld c,(hl)               ; the mask, back from its push
        push ix
        pop hl
        ld a,h
        cp BUF_HI_LO
        jr c,.x
        cp BUF_HI_HI
        jr nc,.x
        sub OWN_HI
        ld h,a
        nextreg 0x50,DATA_PAGE
        ld de,10
        ld b,4
.l:     bit 5,h
        jr nz,.e                ; past the buffer's end
        ld a,(hl)
        and c
        ld (hl),a
        add hl,de
        djnz .l
.e:     push ix                 ; the colours: each cleared pixel the paper
        pop de
        ld b,4
.c:     push bc
        ld a,d
        cp BUF_HI_HI
        jr nc,.ce
        call cpaper8
        ld hl,10
        add hl,de
        ex de,hl
        pop bc
        djnz .c
        jr .cd
.ce:    pop bc
.cd:    nextreg 0x50,255
.x:     R_SET R_AND
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ret

; ---------------------------------------------------------------- 8A80: one record's copy
copy_pre:
        HLIB_R_IN
        push af
        xor a
        ld (v_rows),a
        R_SET R_PRE
        pop af
        HLIB_R_OUT
        ret

; 8B2E: one row of it. HL = the screen row's first byte (bank 7 at 0xC000), HL' = the buffer's. Every register kept.
crow_body:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        ld a,h
        and 0x1F
        ld h,a                  ; the row in the screen-shaped plane
        ld a,(v_rows)
        or a
        jr nz,.n
        ld (v_first),hl
        exx
        ld (v_bfirst),hl        ; and its buffer row
        exx
        jr .n1
.n:     cp 1
        jr nz,.n1
        push hl                 ; the second row: the buffer's row stride (more than G_CNT where the copy is clipped)
        exx
        push hl
        exx
        pop hl
        ld de,(v_bfirst)
        or a
        sbc hl,de
        ld (v_bstride),hl
        pop hl
        ld a,1
.n1:    inc a
        ld (v_rows),a
        exx
        push hl
        exx
        pop de
        ld a,d
        sub OWN_HI
        ld d,a
        ex de,hl                ; HL = the owners' row, DE = the plane's
        ld a,(G_CNT)
        or a
        jr z,.x
        ld c,a
        ld b,0
        nextreg 0x50,DATA_PAGE
!neg_row:
        ldir
        nextreg 0x50,255
        ld hl,(v_nrow)
        inc hl
        ld (v_nrow),hl
        ld hl,(v_nrowb)
        ld a,(G_CNT)
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld (v_nrowb),hl
.x:     R_SET R_ROW
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ret

; after the copy: the cells its rows touched. Two passes (card patch.display-atomic-switch): every changed cell's
; new pattern goes into a sprite not on show; then the new sprites are shown and the old ones hidden in one run of
; attribute writes, and the old ones go back to the pool.
copy_post:
        HLIB_R_IN
        ld (v_sp),sp
        ld sp,stack_top
        push af
        push bc
        push de
        push hl
        push ix
        ld a,(v_rows)
        or a
        jp z,.x
        call hlib_nest_open
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        ld (v_m7),a             ; slot 7 (the screen's bank): the colour planes use it until the end
        call col_rect
        ld a,(v_m7)
        nextreg 0x57,a
        xor a
        call hlib_nest_close
.x:     R_SET R_POST
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        HLIB_R_OUT
        ret

;---------------------------------------------------------------- Enhanced colours
; fcol: HL = a figure byte's address, DE = its buffer byte, C = its opaque bits (one nibble): each opaque pixel of
; the buffer colour plane gets the byte's colour for it (the nibble's pixel k: the byte's pixel k). The table is read
; through slot 7: bank 4's upper half, which the figure loop always has there and the hook never reads (G_P4HI put
; back). A byte read from below 0xC000 (none in the recording) gets 2 or 1 by the ink bits the game writes (L').
; AF, BC, HL lost.
fcol:   push de                 ; the caller's
        ex de,hl                ; HL = the buffer byte, DE = the figure byte's address
        ld a,h
        sub HIGH SITE_BUFFER_BASE
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl               ; the buffer byte's first pixel in its colour plane (two pages)
        ld a,BC_PAGE
        bit 5,h
        jr z,.p0
        inc a
        res 5,h
.p0:    nextreg 0x50,a
        ld a,c
        and 0xF0
        jr nz,.hi
        ld a,c                  ; the low nibble: its four pixels from the fifth
        rlca
        rlca
        rlca
        rlca
        ld c,a
        ld a,l
        add a,4
        ld l,a
.hi:    ld a,d
        cp 0xC0
        jr c,.slow
        rrca
        rrca
        rrca
        and 7
        add a,CT_PAGE
        nextreg 0x57,a          ; the table's page: (address - 0xC000) x 4
        ld a,d
        and 7
        ld d,a
        sla e
        rl d
        sla e
        rl d
        ld a,d
        or 0xE0
        ld d,a                  ; DE = its four colours in slot 7 (aligned: no carry from E)
.go:    sla c
        jr nc,.s0
        ld a,(de)
!neg_col:
        ld (hl),a
.s0:    inc l
        inc e
        sla c
        jr nc,.s1
        ld a,(de)
        ld (hl),a
.s1:    inc l
        inc e
        sla c
        jr nc,.s2
        ld a,(de)
        ld (hl),a
.s2:    inc l
        inc e
        sla c
        jr nc,.s3
        ld a,(de)
        ld (hl),a
.s3:    nextreg 0x50,255
        nextreg 0x57,G_P4HI
        pop de
        ret
; below 0xC000: a noted copy's byte (the reflection) its source's colours, the other way round if it is mirrored
.slow:  push hl
        push bc
        nextreg 0x57,SD_PAGE    ; the copies' notes (slot 7 is set again below, and put back at the end, either way)
        call fslot_in
        pop bc
        pop hl
        jr nz,.ink
        or a
        jp z,.hi                ; not mirrored: as its source
        ld a,d                  ; the table's page and the colours' address, as at .hi
        rrca
        rrca
        rrca
        and 7
        add a,CT_PAGE
        nextreg 0x57,a
        ld a,d
        and 7
        ld d,a
        sla e
        rl d
        sla e
        rl d
        ld a,d
        or 0xE0
        ld d,a
        push hl
        ld hl,c_four + 3        ; its four colours reversed (c_four: aligned)
        ld b,4
.rv:    ld a,(de)
        ld (hl),a
        inc e
        dec l
        djnz .rv
        pop hl
        ld de,c_four
        jr .go
; the four colours from the ink bits the game writes in this nibble (L')
.ink:   exx
        ld a,l
        exx
        bit 2,l                 ; the low nibble's (its plane address moved on 4)
        jr z,.sh
        rlca
        rlca
        rlca
        rlca
.sh:    push hl
        ld h,a
        ld l,4
        ld de,c_four
.sl:    xor a
        sla h
        adc a,1                 ; 2 ink, 1 paper
        ld (de),a
        inc e
        dec l
        jr nz,.sl
        pop hl
        ld de,c_four
        jp .go

; col_rect: the copy's colours, buffer plane (slot 0) to Layer 2 (slot 7): v_rows rows of 8 x G_CNT colours,
; one after another from v_bfirst's, each to the next screen line from v_first's. AF, BC, DE, HL lost.
col_rect:
        ld a,(G_CNT)
        or a
        ret z
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld (c_pn2),hl           ; colours a row
        ld hl,(v_bstride)
        add hl,hl
        add hl,hl
        add hl,hl
        ld (c_bstep),hl         ; colours from a buffer row to the next
        ld hl,(v_bfirst)
        ld de,-SITE_BUFFER_BASE
        add hl,de
        add hl,hl
        add hl,hl
        add hl,hl
        ld (c_bsrc),hl          ; the first row's first colour in the buffer plane
        ld hl,(v_first)
        ld (c_sdst),hl
        ld a,(v_rows)
        ld b,a
.row:   push bc
        ld hl,(c_sdst)          ; the screen line (offset): Layer 2's page y / 32, offset (y & 31) x 256 + x
        ld a,h
        and 0x18
        rrca
        rrca
        bit 7,l
        jr z,.pg
        inc a
.pg:    add a,SC_PAGE
        ld (c_lpg),a
        nextreg 0x57,a
        ld a,l
        rlca
        rlca
        rlca
        and 3
        rlca
        rlca
        rlca
        ld d,a
        ld a,h
        and 7
        or d
        or 0xE0
        ld d,a
        ld a,l
        and 31
        rlca
        rlca
        rlca
        ld e,a                  ; DE: the line's first pixel in Layer 2, slot 7 (a row never crosses a page)
        ld a,(v_pics)
        or a
        jr z,.nopic
        push de                 ; the room's picture under the row first (its PR page: Layer 2's layout)
        ld a,(c_lpg)
        add a,PR_PAGE - SC_PAGE
        nextreg 0x50,a
        ld a,d
        and 0x1F
        ld h,a
        ld l,e
        ld bc,(c_pn2)
!neg_prow:
        ldir
        pop de
.nopic:
        ld hl,(c_bsrc)
        push hl
        ld bc,(c_bstep)
        add hl,bc
        ld (c_bsrc),hl
        pop hl
        ld bc,(c_pn2)
        ld a,h
        rlca
        rlca
        rlca
        and 1
        add a,BC_PAGE
        nextreg 0x50,a
        res 5,h                 ; HL: in slot 0
        push hl
        add hl,bc               ; where the row's colours end
        ld a,h
        cp 0x20
        jr c,.fit
        jr nz,.cross
        ld a,l
        or a
        jr nz,.cross
.fit:   pop hl                  ; in this page, or ending at its end exactly (0x2000)
        jr .one
.cross: pop hl
.two:   push bc                 ; across the buffer plane's two pages: the count kept (the rest is never 0)
        push hl
        push de
        ex de,hl
        ld hl,0x2000
        or a
        sbc hl,de
        ld b,h
        ld c,l                  ; BC = the room left in this page
        pop de
        pop hl
        ex (sp),hl              ; HL = the count, the source kept
        or a
        sbc hl,bc
        ex (sp),hl              ; HL = the source, the rest kept
        ld a,(v_skip)
        ldirx                   ; (v_skip: the colour that lets the picture show; else one no pixel has)
        ld a,BC_PAGE + 1
        nextreg 0x50,a
        ld hl,0
        pop bc
.one:   ld a,(v_skip)
!neg_ccopy:
        ldirx
        ld hl,(c_sdst)          ; the next screen line
        inc h
        ld a,h
        and 7
        jr nz,.nl
        ld a,l
        add a,32
        ld l,a
        jr c,.nl
        ld a,h
        sub 8
        ld h,a
.nl:    ld (c_sdst),hl
        pop bc
        dec b
        jp nz,.row
        nextreg 0x50,255
        ret

; pcopy: BC bytes (1 to 256) between a plane of 8K pages from c_pbase (at its offset HL: 16 bits, may cross a page)
; and DE in the code page: into DE when c_pdir is 0, out of DE when it is not. DE moves on. AF, BC, DE, HL lost.
pcopy:  ld a,h
        rlca
        rlca
        rlca
        and 7
        ld (c_ppg),a
        ld a,h
        and 0x1F
        ld h,a
        push hl                 ; the offset in its page
        push de
        ex de,hl
        ld hl,0x2000
        or a
        sbc hl,de               ; room left in the page
        pop de
        push hl
        or a
        sbc hl,bc
        pop hl
        jr c,.two
        pop hl                  ; all in one page
        call .one
        jr .done
.two:   push bc
        ld b,h
        ld c,l                  ; the room first
        pop hl
        or a
        sbc hl,bc               ; the rest
        ex (sp),hl
        call .one
        ld hl,c_ppg
        inc (hl)
        pop bc
        ld hl,0                 ; the rest from the next page's start
        call .one
.done:  nextreg 0x50,255
        ret
.one:   ld a,(c_pbase)
        push hl
        ld hl,c_ppg
        add a,(hl)
        pop hl
        nextreg 0x50,a
        ld a,(c_pdir)
        or a
        jr nz,.out
        ldir
        ret
.out:   ex de,hl
        ldir
        ex de,hl
        ret

; ---------------------------------------------------------------- 7053: a figure's rows mirrored in place
; LD A,(8DFD): the game mirrors B rows of C bytes from HL (bank 4) when a character turns: each row's 4 x C colours
; are put in reverse order with them (a byte's four colours reversed, the bytes swapped end for end). Every register
; kept.
mirror_body:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN v_speed3
        push bc
        push hl
        call hlib_nest_open     ; its time is the hook's, not the original's
        pop hl
        pop bc
        ld a,h
        cp 0xC0
        jr c,.lo                ; not bank 4's: a figure's copy in a buffer (the reflection, fcopy_body)
        ld a,c
        or a
        jr z,.x
        cp 64
        jr nc,.x                ; wider than the bounce buffer (never: the game's are 4 and 5 bytes)
.row:   push bc
        push hl
        ld a,h
        and 0x3F
        ld h,a
        add hl,hl
        add hl,hl               ; the row's first colour in the table
        push hl
        ld a,c
        add a,a
        add a,a
        ld (c_pn),a             ; 4 x C colours
        ld c,a
        ld b,0
        ld a,CT_PAGE
        ld (c_pbase),a
        xor a
        ld (c_pdir),a
        ld de,c_bnc
        call pcopy
        ld a,(c_pn)             ; reversed in the bounce buffer (aligned: L and E are the indices)
        ld e,a
        dec e
        ld d,HIGH c_bnc
        ld hl,c_bnc
        srl a
        ld b,a
.rv:    ld a,(de)
        ld c,(hl)
        ld (hl),a
        ld a,c
!neg_mirror:
        ld (de),a
        inc l
        dec e
        djnz .rv
        pop hl
        ld a,(c_pn)
        ld c,a
        ld b,0
        ld a,1
        ld (c_pdir),a
        ld de,c_bnc
        call pcopy
        pop hl
        pop bc
        ld a,c                  ; the next row
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        djnz .row
        jr .x
.lo:    call m7in               ; its note's order flips (its colours follow its source's, fcol): the notes' page
        nextreg 0x57,SD_PAGE    ; at slot 7, then slot 7 back
        call fslot_flip
        call m7out
.x:     xor a
        call hlib_nest_close
        HLIB_SPEED_OUT v_speed3
        R_SET R_MIRROR
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ret

; ---------------------------------------------------------------- 553B, 8CE7, 7D84: the whole window is drawn again
; Every sprite hidden and given back, the screen plane cleared. Every register kept.
hide1_body:
        HLIB_R_IN
        call hide
        push af
        R_SET R_HIDE
        pop af
        HLIB_R_OUT
        ret
; the window clear (553B, the fill byte in A): Layer 2's window filled with it too (a set bit ink, a clear one paper)
wclr_body:
        HLIB_R_IN
        call hide
        call l2fill
        call pic_get            ; the room's picture ready (the lamp-lit library shows it through its light)
        push af
        R_SET R_HIDE
        pop af
        HLIB_R_OUT
        ret
hide2_body:
        HLIB_R_IN
        call hide
        call pic_show           ; a lit room drawn: its whole picture into Layer 2's window
        push af
        R_SET R_HIDE + 1
        pop af
        HLIB_R_OUT
        ret
hide:   ld (v_sp),sp
        ld sp,stack_top
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN v_speed2
        call hlib_nest_open
        xor a                   ; every sprite hidden, ours or not: nothing of a room is left over another
.h:
!neg_hide:
        nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld hl,cell_spr
        ld b,NCELL
.c:     ld (hl),0xFF
        inc hl
        djnz .c
        ld hl,free
        xor a
.f:     ld (hl),a
        inc hl
        inc a
        cp NSPR
        jr nz,.f
        ld (v_nfree),a
        xor a                   ; full colour: no sprite pass marks v_any, so the screen plane is cleared every time
        ld (v_any),a
        nextreg 0x50,DATA_PAGE
        ld hl,0
        ld de,1
        ld bc,0x17FF
        ld (hl),l
        ldir
        nextreg 0x50,255
.d:     xor a
        call hlib_nest_close
        HLIB_SPEED_OUT v_speed2
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        ret


;---------------------------------------------------------------- full colour: the scenery
; m7in / m7out: slot 7's page kept in c_m7 / put back. AF (and BC: m7in) lost.
m7in:   ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        ld (c_m7),a
        ret
m7out:  ld a,(c_m7)
        nextreg 0x57,a
        ret

; tcolp: HL = tile c_tt's 128 colours at slot 7 (its page mapped). AF lost.
tcolp:  ld a,(c_tt)
        rlca
        rlca
        and 3
        add a,TT_PAGE
        nextreg 0x57,a
        ld a,(c_tt)
        and 63
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        or 0xE0
        ld h,a
        ret

; tcol: a buffer tile's painted colours into the buffer colour plane: tile c_tt, DE its first buffer byte; rows as the
; game's (8DAA: two bytes, then the row step). A tile's colours are 0 where it is transparent: LDIX (a copy unless
; the byte equals A = 0) leaves those pixels as they are. AF, BC, DE, HL lost; slots 0 and 7 put back.
tcol:   ld (c_tde),de
        call m7in
        call tcolp
        ld b,8
.r:     push bc
        ld de,(c_tde)
        call tbyte
        ld de,(c_tde)
        inc de
        call tbyte
        ld a,(G_STRIDE)         ; the next row: the second byte + the step (the game's ADD A,E)
        add a,e
        ld e,a
        jr nc,.k
        inc d
.k:     ld (c_tde),de
        pop bc
        djnz .r
        nextreg 0x50,255
        jp m7out

; bplane: DE = a buffer byte -> HL = its first colour in the buffer plane at slot 0 (the page mapped). AF lost.
bplane: ld hl,-SITE_BUFFER_BASE
        add hl,de
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        rlca
        rlca
        rlca
        and 1
        add a,BC_PAGE
        nextreg 0x50,a
        res 5,h
        ret

; tbyte: DE = a buffer byte, HL = its 8 tile colours (0: transparent): into the buffer plane; HL += 8. DE kept;
; AF, BC lost.
tbyte:  ld a,d
        cp BUF_HI_LO
        jr c,.skip
        cp BUF_HI_HI
        jr nc,.skip
        push de
        push hl
        call bplane
        ex de,hl
        pop hl
        xor a
!neg_tcol:
        ldix
        ldix
        ldix
        ldix
        ldix
        ldix
        ldix
        ldix
        pop de
        ret
.skip:  ld bc,8
        add hl,bc
        ret

; cpaper8: DE = a buffer byte, C = the darkness's AND mask for it: each pixel it clears the darkness's colour (v_dark).
; DE kept; AF, BC, HL lost.
cpaper8:
        ld a,c
        inc a
        ret z
        ld a,d
        cp BUF_HI_LO
        ret c
        push de
        call bplane
        ld a,(v_dark)           ; the paper, or black with the pictures
        ld e,a
        ld b,8
.px:    sla c
        jr c,.n
!neg_dcol:
        ld (hl),e
.n:     inc l
        djnz .px
        pop de
        ret

; stile_body: A = the tile, DE = its first screen byte (bank 7 at 0xC000): its painted colours into Layer 2 where its
; mask (bank 7, 0xDB00 + 32 x tile) is clear, rows as the game's (8D88: two bytes, then the next line). Every register
; kept.
stile_body:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN v_speed4
        ld (c_tt),a
        ld (c_tde),de
        call hlib_nest_open     ; inside an update's window its time is the hook's
        ld a,(v_pics)
        or a
        jr nz,.pics             ; the room's picture is already there (pic_show)
        call m7in
        call tcolp              ; (the screen's tiles are the buffer's: the engine checks)
        ld de,(c_tde)
        ld b,8
.r:     push bc
        call lbyte
        inc e
        call lbyte
        dec e
        inc d
        pop bc
        djnz .r
        nextreg 0x50,255
        call m7out
.pics:  xor a
        call hlib_nest_close
        HLIB_SPEED_OUT v_speed4
        pop hl
        pop de
        pop bc
        pop af
        push af
        R_SET R_STILE
        pop af
        HLIB_R_OUT
        ret

; lbyte: DE = a screen byte (bank 7 at 0xC000), HL = its 8 tile colours (0: transparent): into Layer 2 (slot 0); HL
; += 8. DE kept; AF, BC lost.
lbyte:  push de
        push hl
        ld a,d
        and 0x18
        rrca
        rrca
        bit 7,e
        jr z,.p
        inc a
.p:     add a,SC_PAGE
        nextreg 0x50,a
        ld a,e
        rlca
        rlca
        rlca
        and 3
        rlca
        rlca
        rlca
        ld h,a
        ld a,d
        and 7
        or h
        ld h,a
        ld a,e
        and 31
        rlca
        rlca
        rlca
        ld l,a
        ex de,hl
        pop hl
        xor a
!neg_lcol:
        ldix
        ldix
        ldix
        ldix
        ldix
        ldix
        ldix
        ldix
        pop de
        ret

; ---------------------------------------------------------------- the in-game menu
; The sound is the AY's, played by the interrupt handler: its three volumes are kept and set to 0 while the menu is up.
        MACRO pause_sound
        ld hl,v_ay
        ld e,8
.ps:    ld bc,HW_PORT_AY_REG
        out (c),e
        in a,(c)
        ld (hl),a
        inc hl
        ld b,0xBF
        xor a
        out (c),a
        inc e
        ld a,e
        cp 11
        jr nz,.ps
        call mu_mute            ; and the music's two AYs
        ENDM
        MACRO resume_sound
        ld hl,v_ay
        ld e,8
.rs:    ld bc,HW_PORT_AY_REG
        out (c),e
        ld a,(hl)
        inc hl
        ld b,0xBF
        out (c),a
        inc e
        ld a,e
        cp 11
        jr nz,.rs
        call mu_resume
        ENDM
        MACRO draw_settings
        call pz_show
        ENDM
        MACRO handle_settings
        call pz_keys
        ENDM
home_art EQU HOME_ART
options_art EQU OPTIONS_ART
; the shared menu's colours, as the other games with it have them (RGB333 pairs)
menu_palette: db 0x00,0x00, 0x00,0x01, 0x24,0x01, 0x45,0x01, 0x69,0x00, 0xFA,0x00, 0x2F,0x01, 0xFF,0x01

; pz_menu: from the update's end, interrupts off. The menu's own stack; the pictures' page at slot 0; the runtime's
; "controller attached" byte (0xBEF0, in this game's interrupt vector table) zero while it runs; the NextREG selection
; and every register kept.
pz_menu:
        ld (v_msp),sp
        ld sp,stack_top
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
        ld bc,HW_PORT_NEXT_REG_SELECT
        in a,(c)
        push af
        ld hl,controller_page
        ld a,(hl)
        push af
        ld (hl),0
        nextreg 0x50,ART_PAGE
        ld bc,0x123B            ; Layer 2 hidden: the menu is drawn on the ULA screen
        xor a
        out (c),a
        call menu
        ld bc,0x123B
        ld a,2
        out (c),a
        nextreg 0x50,255
        pop af
        ld (controller_page),a
        pop af
        ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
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
        ld sp,(v_msp)
        ret

pz_show:
        ld a,(T_OBEY)
        cp 0x3A
        ld a,1
        jr z,.o
        xor a
.o:     ld de,HW_ATTR+32*8+25
        call state
        ld a,(T_DAYS)
        or a
        ld a,1
        jr z,.d
        xor a
.d:     ld de,HW_ATTR+32*11+25
        jp state

pz_keys:
        ld a,0xF7
        in a,(0xFE)
        bit 4,a                 ; 5
        jr z,pz_redef
        bit 2,a                 ; 3
        jr z,.obey
        bit 3,a                 ; 4
        ret nz
        ld hl,T_DAYS
        ld a,(hl)
        or a
        ld (hl),0
        jr nz,.done
        ld (hl),0x3C
        jr .done
.obey:  ld hl,T_OBEY
        ld a,(hl)
        cp 0x3A
        ld (hl),0x3A
        jr nz,.done
        ld (hl),0x32
.done:  call pz_show
        jp release

; pz_redef: Options' 5. A key for each move in turn: the line of 5 asks for it, then shows the key pressed. Refused:
; Caps and Symbol Shift and the digits (the quick positions' and the joysticks' keys), and a key given to an earlier
; move this time. Each move's two table entries (the Amstrad cursor key's and the letter's) get the key: the arrows,
; joysticks and pads follow it (kpress reads the table). Space (drop an object, go on at a prompt) is not redefined.
pz_redef:
        call krelease
        xor a
        ld (k_n),a
.move:  ld a,(k_n)
        ld l,a
        add a,a
        add a,a
        ld h,a
        add a,a
        add a,a
        add a,h
        add a,l                 ; 21 n
        ld l,a
        ld h,0
        ld de,REDEF_TEXT
        add hl,de
        ld de,HW_ATTR+32*14+3
        ld c,0x0F               ; the menu's line colour (white ink on blue)
        call pz_line
.wait:  call kscan
        ld c,a
        inc a
        jr z,.wait              ; none
        ld a,c
        or a
        jr z,.wait              ; Caps Shift (entry 0x00)
        cp 0x0F
        jr z,.wait              ; Symbol Shift
        and 7
        cp 3
        jr z,.wait              ; 1-5
        cp 4
        jr z,.wait              ; 6-0
        ld hl,k_new
        ld a,(k_n)
        or a
        jr z,.ok
        ld b,a
.dup:   ld a,(hl)
        cp c
        jr z,.wait
        inc hl
        djnz .dup
.ok:    ld (hl),c
        ld a,(k_n)
        add a,a
        ld e,a
        ld d,0
        ld hl,redef_entries
        add hl,de
        ld e,(hl)
        inc hl
        ld a,(hl)
        ld hl,KEYTAB
        add hl,de
!neg_redef:
        ld (hl),c
        ld e,a
        ld hl,KEYTAB
        add hl,de
        ld (hl),c
        ld a,c
        call kname
        ld de,HW_ATTR+32*14+24
        ld c,6*8
        call pz_line
        call krelease
        ld hl,k_n
        inc (hl)
        ld a,(hl)
        cp 4
        jr nz,.move
        ld hl,options_art
        call draw
        call pz_show
        jp release
; the moves' two table entries: forward, turn left, turn right, Adso
redef_entries: db 0x00,K_FWD, 0x08,K_LEFT, 0x01,K_RIGHT, 0x02,K_ADSO

        INCLUDE "pause/runtime.inc"
; kname: A = a table entry -> HL = its key's name, 0-terminated, 7 characters. AF, DE lost.
kname:  ld e,a
        and 7
        ld d,a
        add a,a
        add a,a
        add a,d                 ; row x 5
        ld d,a
        ld a,e
        rrca
        rrca
        rrca
        and 7
        add a,d
        ld e,a
        ld d,0
        ld hl,k_chars
        add hl,de
        ld a,(hl)
        ld hl,REDEF_ENTER
        cp 'e'
        ret z
        ld hl,REDEF_SPACE
        cp 's'
        ret z
        ld hl,k_name
        ld (hl),a
        ret
k_chars: db "?ZXCV", "ASDFG", "QWERT", "12345", "09876", "POIUY", "eLKJH", "s?MNB"
k_name: db "X      ",0
; ---------------------------------------------------------------- 94A0: a figure copied into a buffer (the reflection)
; pz_line: the shared runtime's print_line with the glyphs from REDEF_FONT in the pictures' page (slot 0 in the menu):
; the redefine prompts in the build's language (Cyrillic has codes past the menu font's Z). HL = the text (0 at its
; end), DE = its first attribute cell, C = the colour. AF, B, DE, HL lost.
pz_line:
        ld a,(hl)
        inc hl
        or a
        ret z
        push af
        ld a,c
        ld (de),a
        pop af
        push hl
        push de
        sub 32
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        push bc
        ld bc,REDEF_FONT
        add hl,bc
        ld a,d
        sub 0x58
        rlca
        rlca
        rlca
        or 0x40
        ld d,a
        ld b,8
.g:     ld a,(hl)
        ld (de),a
        inc hl
        inc d
        djnz .g
        pop bc
        pop de
        pop hl
        inc de
        jr pz_line

; fcopy_body: the copy about to be made (HL its graphic in bank 4, DE its buffer address below 0xC000, BC its length;
; IX the figure's record, (IX+5) its bytes a row) noted (fslot_put), not yet mirrored (the game's JP 7053 then mirrors
; it, and mirror_body flips the note); then the game's LDIR. Registers, flags and R as the original's at 94A3 (R set
; before the LDIR, whose own count cancels: R_FCOPY a constant).
fcopy_body:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        call m7in               ; slot 7 kept (the copy's source may lie there); the notes' page (SD_PAGE) in its place
        nextreg 0x57,SD_PAGE
        pop hl
        pop de
        pop bc
        push bc
        push de
        push hl
!neg_fcopy:
        call fslot_put
        call m7out
        pop hl
        pop de
        pop bc
        R_SET R_FCOPY
        pop af
        HLIB_R_OUT
        ldir
        ret
code_end:
        ASSERT code_end <= 0x3300

; ---------------------------------------------------------------- state (at a fixed place: the pace library's
; optional parts change the code's length between the assembler's passes)
        ORG 0x3300
state_lo:
v_sp:   dw 0
v_msp:  dw 0
v_ay:   ds 3
v_r:    ds 3
v_npend: db 0
v_open: db 0                    ; the update's window is open
v_nbyte: dw 0                   ; small hooks run in this update, by kind
v_ntile: dw 0
v_nrow: dw 0
v_ndark: dw 0
v_nrowb: dw 0                   ; bytes the copied rows moved
v_tgt:  ds 3                    ; the update window's target, sixteenths
v_tickc: db TICK_N
v_tickb: db TICK_B
pend:   ds NPEND*3              ; cell, new sprite or 0xFF, old sprite or 0xFF
v_speed: db 0
v_speed2: db 0
v_pace: ds 26
v_rows: db 0                    ; rows the copy in hand has moved
v_first: dw 0                   ; its first row, in the screen plane
v_any:  db 0                    ; a cell has had figure pixels since the last hide
v_nfree: db NSPR
c_cx0:  db 0
c_cx1:  db 0
c_cy1:  db 0
c_idx:  db 0
c_half: db 0
c_buf:  ds 64                   ; a cell: 16 lines of owner, owner, screen, screen
c_lp:   dw 0
v_bfirst: dw 0                  ; the copy's first buffer row
v_m7:   db 0                    ; slot 7 at copy_post's entry
c_bsrc: dw 0                    ; col_rect: the next source colour, destination row, colours a row
c_sdst: dw 0
c_pn2:  dw 0
c_bstep: dw 0
v_bstride: dw 0                 ; the copy's buffer rows: bytes from one to the next
c_pbase: db 0                   ; pcopy: the plane's first page, the page it is in, the direction
c_ppg:  db 0
c_pdir: db 0
c_pn:   db 0                    ; the mirror: colours a row
v_speed3: db 0
c_lines: ds 32                  ; its 16 lines' offsets in the plane
c_tt:   db 0                    ; full colour: the tile in hand
c_tde:  dw 0                    ; its first buffer or screen byte
c_tmask: ds 16                  ; its 8 rows' two mask bytes
c_m7:   db 0                    ; slot 7 at the tile hooks' entry
c_fl:   dw 0                    ; bcfill: colours still to fill
c_pat:  ds 8                    ; l2fill: the fill byte's 8 colours
c_fv:   db 0                    ; pfill: the value
c_fsp:  dw 0                    ; pfill: SP while it pushes
v_speed4: db 0
k_rows: ds 9                    ; the keyboard's rows as the game is given them this scan, then the pads
k_modes: db 0                   ; the Next's joystick modes (kread)
v_speed5: db 0                  ; the scan's speed (key_body)
k_n:    db 0                    ; pz_redef: the move being asked for
v_start: db 1                   ; 1 until the front end has run (the engine's replay starts it at 0)
k_new:  ds 4                    ; and the keys given so far
        ALIGN 4
c_four: ds 4                    ; a figure byte's four colours
free:
N = 0
        DUP NSPR
        db N
N = N + 1
        EDUP
cell_spr: ds NCELL,0xFF
stack:  ds 200
stack_top:
state_end:
        ASSERT state_end <= c_bnc

; the Enhanced colours' buffers
        ORG 0x3600
c_bnc:  ds 256                  ; a mirrored row's colours on their way
; full colour: more code (the main block is full)
; bcfill: BC buffer bytes from DE: their pixels' colours (c_bv) (the buffer plane, two pages). AF, BC, DE, HL lost;
; slot 0 back.
bcfill: ld a,b
        or c
        ret z
        ld hl,-SITE_BUFFER_BASE
        add hl,de
        add hl,hl
        add hl,hl
        add hl,hl
        ex de,hl                ; DE = the first colour's offset in the plane
        ld h,b
        ld l,c
        add hl,hl
        add hl,hl
        add hl,hl               ; HL = the colours
.pg:    ld (c_fl),hl
        ld a,d
        rlca
        rlca
        rlca
        and 1
        add a,BC_PAGE
        nextreg 0x50,a
        res 5,d
        ld hl,0x2000
        or a
        sbc hl,de               ; the room left in this page
        ld bc,(c_fl)
        push hl
        or a
        sbc hl,bc
        pop hl
        jr c,.n                 ; less room than colours: this page's room now
        ld h,b
        ld l,c                  ; all of them here
.n:     push hl
        ld b,h
        ld c,l
        ld a,(c_bv)
        ld (c_fv),a
!neg_bfill:
        call pfill
.one:   pop bc
        ld hl,(c_fl)
        or a
        sbc hl,bc
        jr z,.done
        ld de,0x2000            ; the rest from the second page's start
        jr .pg
.done:  nextreg 0x50,255
        ret

; pfill: BC bytes (1 to 0x2000) from DE (slot 0) set to (c_fv): with interrupts off by PUSH from the end down (two
; bytes in 11 T: the update's hooks run with interrupts off), else LDIR. AF, BC, DE, HL lost.
pfill:  ld a,i                  ; P/V = IFF2, read twice (an interrupt taken at the end of LD A,I reads 0)
        jp pe,.slow
        ld a,i
        jp pe,.slow
        ld (c_fsp),sp
        ld h,d
        ld l,e
        add hl,bc               ; the end
        ld a,(c_fv)
        bit 0,c
        jr z,.ev
        dec hl
        ld (hl),a               ; an odd count: the last byte alone
        dec bc
.ev:    ld e,a
        ld d,a
        ld a,b
        or c
        jr z,.done
        ld sp,hl
        ex de,hl                ; HL = the value twice
        srl b
        rr c                    ; BC = words
.l16:   ld a,b
        or a
        jr nz,.big
        ld a,c
        cp 16
        jr c,.rest
.big:   push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        push hl
        ld a,c
        sub 16
        ld c,a
        jr nc,.l16
        dec b
        jr .l16
.rest:  ld a,c
        or a
        jr z,.done
.r1:    push hl
        dec c
        jr nz,.r1
.done:  ld sp,(c_fsp)
        ret
.slow:  ld h,d
        ld l,e
        ld a,(c_fv)
        ld (hl),a
        dec bc
        ld a,b
        or c
        ret z
        inc de
        ldir
        ret

; l2fill: A = the window clear's fill byte: Layer 2's window (lines 0-159) filled with it, a set bit ink, a clear one
; paper, at 28 MHz in a nest window. Every register kept.
l2fill: push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN v_speed4
        push af
        call hlib_nest_open
        pop af
        ld c,a
        ld hl,c_pat
        ld b,8
.p:     sla c
        ld a,PAPER
        jr nc,.q
        ld a,INK
.q:     ld (hl),a
        inc hl
        djnz .p
        ld a,(c_pat)            ; one colour in all 8 (the game's fill is 0: paper): by pfill
        ld hl,c_pat + 1
        ld b,7
.one:   cp (hl)
        jr nz,.pat
        inc hl
        djnz .one
        ld (c_fv),a
        ld a,SC_PAGE
.pg1:   push af
        nextreg 0x50,a
        ld de,0
        ld bc,0x2000
!neg_l2fill:
        call pfill
        pop af
        inc a
        cp SC_PAGE + 5
        jr nz,.pg1
        jr .fin
.pat:   ld a,SC_PAGE
.pg:    push af
        nextreg 0x50,a
        ld hl,c_pat
        ld de,0
        ld bc,8
        ldir
        ld hl,0
        ld de,8
        ld bc,0x2000 - 8
        ldir
        pop af
        inc a
        cp SC_PAGE + 5
        jr nz,.pg
.fin:   nextreg 0x50,255
        xor a
        call hlib_nest_close
        HLIB_SPEED_OUT v_speed4
        pop hl
        pop de
        pop bc
        pop af
        ret

page_end:
        ASSERT page_end <= 0x386E

; ---- veneers: the same bytes in the ROM the game sees and in the code page
        ORG 0x386E
ven:
; 879B LD SP,(6B40): there is something to draw. Interrupts are off here. The instruction's own load comes first: the
; sort's list is above that SP and live, the stack below it is free.
h_open: ld sp,(SITE_LOCAL_UPDATE_SAVED_SP)
        nextreg 0x51,CODE_PAGE
        call upd_open
        nextreg 0x51,255
        jp SITE_LOCAL_UPDATE_OPEN+4
; 8796 CALL 8DDF / EI / RET: the update ends
x_out:  nextreg 0x51,CODE_PAGE
        call upd_close
        nextreg 0x51,255
        push hl
        ld hl,SITE_LOCAL_UPDATE_EXIT+3
        ex (sp),hl
        jp G_BANK4
; 886A LD L,E / LD H,D / INC DE
h_clr:  nextreg 0x51,CODE_PAGE
        call clr_body
        nextreg 0x51,255
        ld l,e
        ld h,d
        inc de
        ret
; 8DAA EXX / LD L,A / LD H,0
h_tile: nextreg 0x51,CODE_PAGE
        call tile_body
        nextreg 0x51,255
        exx
        ld l,a
        ld h,0
        ret
; 898C LD A,(DE) / EXX / AND C
h_byte: nextreg 0x51,CODE_PAGE
        call byte_body
        nextreg 0x51,255
        ld a,(de)
        exx
        and c
        ret
; 7053 LD A,(8DFD)
h_mirror:
        nextreg 0x51,CODE_PAGE
        call mirror_body
        nextreg 0x51,255
        ld a,(SITE_LOCAL_BANK_CURRENT)
        ret
; 8A80 CALL 8AA8
h_copy: nextreg 0x51,CODE_PAGE
        call copy_pre
        nextreg 0x51,255
        call G_COPY
        nextreg 0x51,CODE_PAGE
        call copy_post
        nextreg 0x51,255
        ret
; 8B2E PUSH HL / EXX / POP DE
h_crow: nextreg 0x51,CODE_PAGE
        call crow_body
        nextreg 0x51,255
        push hl
        exx
        pop de
        ret
; 89DE LD (HL),0 / INC DE
h_dfill:
        nextreg 0x51,CODE_PAGE
        call dfill_body
        nextreg 0x51,255
        ld (hl),0
        inc de
        ret
; 8A2B LD E,L / LD D,H / INC DE
h_dfill2:
        nextreg 0x51,CODE_PAGE
        call dfill_body
        nextreg 0x51,255
        ld e,l
        ld d,h
        inc de
        ret
; 8A4D LD A,(IX+0)
h_dand: nextreg 0x51,CODE_PAGE
        call dand_body
        nextreg 0x51,255
        ld a,(ix+0)
        ret
; 7D84 LD HL,0: the spiral wipe
h_hide3:
        nextreg 0x51,CODE_PAGE
        call hide1_body
        nextreg 0x51,255
        ld hl,0
        ret
; the window clear's LD B,160 / LD (fill),A: both of its ways in (its own entry and the JR from 0x5533) pass here
h_hide1:
        nextreg 0x51,CODE_PAGE
        call wclr_body
        nextreg 0x51,255
        ld b,160
        ld (SITE_LOCAL_WINDOW_FILL+1),a
        jp SITE_LOCAL_WINDOW_CLEAR+5    ; the site is a JP over both instructions: on past them, no padding run
; 6D79 IN A,(C) / OR 0xE0: a keyboard row, the Next's arrows and pads added
h_key:  nextreg 0x51,CODE_PAGE
        call key_body
        nextreg 0x51,255
        ret
; 8D6B / 8D72 CALL NZ,8D88: a room's tile onto the screen: into Layer 2 too, then the game's own
h_stile:
        nextreg 0x51,CODE_PAGE
        call stile_body
        nextreg 0x51,255
        jp G_STILE
; 7D4F LD A,(HL) / LD HL,D800: the window's colours (day or night, by floor)
h_attr: nextreg 0x51,CODE_PAGE
        call attr_body
        nextreg 0x51,255
        ld a,(hl)
        ld hl,0xD800
        ret
; 77B3 782A 8FF5 91FF 9246 94E1 95DE 965D CALL 7657: a row of the panel written: what that writer wrote in it into
; Layer 2 too (A: which writer; the game's next line sets A itself), then the next line
h_hud0: ld a,0
        jr h_hudrow
h_hud1: ld a,1
        jr h_hudrow
h_hud2: ld a,2
        jr h_hudrow
h_hud3: ld a,3
        jr h_hudrow
h_hud4: ld a,4
        jr h_hudrow
h_hud5: ld a,5
        jr h_hudrow
h_hud6: ld a,6
        jr h_hudrow
h_hud7: ld a,7
        jr h_hudrow
h_hudrow:
        nextreg 0x51,CODE_PAGE
        call hudrow_body
        nextreg 0x51,255
        jp G_DOWN
; 6805 CALL 4B30, the interrupt handler's: a frame of the music (music.game, MUSIC_PAGE at slot 7), then the game's
; own sound. The interrupt may come anywhere, inside a hook too: the NextREG selection (a hook may be between its select
; and its read) and slot 7 are put back as they were; slot 1 is left alone (the music needs none of it).
h_music:
        push af
        push bc
        ld bc,HW_PORT_NEXT_REG_SELECT
        in a,(c)
        push af
        ld a,7                  ; the clock: 28 MHz from here (the hook's time, uncredited, kept small)
        out (c),a
        inc b
        in a,(c)
        nextreg 0x07,3
        push af
        dec b
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        push af
        dec b
        ld a,0x51
        out (c),a
        inc b
        in a,(c)                ; slot 1 as found: 255 the game's code, the code page a hook's (A to music.game)
        push af
        nextreg 0x57,MUSIC_PAGE
        nextreg 0x51,CODE_PAGE  ; the pace library's (music.game's nest window)
        call music.game
        pop af
        nextreg 0x51,a
        pop af
        nextreg 0x57,a
        pop af
        and 3
        nextreg 0x07,a
        pop af
        ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
        pop bc
        pop af
        jp G_SOUND
; 94A0 LDIR / POP HL: a figure copied into a buffer (the reflection): noted and the LDIR run (fcopy_body), then the
; game's POP HL in its place (the hook's return dropped first)
h_fcopy:
        nextreg 0x51,CODE_PAGE
        call fcopy_body
        nextreg 0x51,255
        pop hl
        ex (sp),hl
        ret
; 8CE7 CALL 8DDA
h_hide2:
        nextreg 0x51,CODE_PAGE
        call hide2_body
        nextreg 0x51,255
        jp G_BANK7
regblock:
        ds 20
; ---- the Next's controls (here: the main block is full; they run with the code page in slot 1)
; 6D79 IN A,(C) / OR 0xE0 in the game's keyboard scan (6D70: rows 0x7FFE, 0xBFFE ... 0xFEFE into its key buffers).
; key_body: B = the row's port high byte, C = 0xFE -> A = the row as the game is given it, flags as OR 0xE0's. At the
; scan's first row (0x7F) the keyboard, the Next's joystick modes and the pads are read once (kread). Every other
; register kept; R as the original's two instructions leave it.
key_body:
        HLIB_R_IN
        HLIB_SPEED_IN v_speed5  ; 28 MHz: the scan's extra work in a sixth of the time
        push bc
        push de
        push hl
        ld a,b
        cp 0x7F
        jr nz,.row
        call kread              ; the scan's first row (B lost there)
        ld a,0x7F
.row:   ld hl,k_rows
        ld c,8
.f:     rrca
        jr nc,.got
        inc hl
        dec c
        jr nz,.f
.got:   HLIB_SPEED_OUT v_speed5
        R_SET R_KEY
        ld a,(hl)
        pop hl
        pop de
        pop bc
        or 0xE0
        HLIB_R_OUT
        ret

; kread: the 8 rows into k_rows (k_rows + k: the row whose port has bit 8 + k clear). Symbol Shift held: nothing more
; (the game's Symbol + 1-9 saves a quick position). Else the keys below become the keys the game's table holds for
; the actions (so a redefined key follows), and are hidden:
;   Caps + 5 6 7 8, the Next's arrow keys: left, Adso, forward, right (the remake's classic layout: Down sends Adso);
;     the arrow's Caps is hidden too. Caps + 1-4 and 9 still load a quick position (Caps + 5-8 are the arrows).
;   without Caps, by the Next's joystick modes (NR $05, both joysticks):
;     1 2 3 4 5: a Sinclair 2 joystick (left, right, Adso, forward, Space); with no Sinclair 2 joystick 5 is a cursor
;       joystick's left;
;     6 7 8 9 0: a Sinclair 1 joystick (left, right, Adso, forward, Space); with none, a cursor joystick's 6 7 8 0 (Adso,
;       forward, right, Space).
;   a Kempston or Mega Drive pad (port 0x1F, or 0x37 for the second Kempston / MD): up forward, left, right, down Adso,
;     fire Space; MD A Adso, C and start Space.
; AF, BC, DE, HL lost.
kread:  ld hl,k_rows
        ld b,0xFE
.r:     ld c,0xFE
        in a,(c)
        ld (hl),a
        inc hl
        rlc b
        jr c,.r
        ld a,(k_rows + 7)
        and 2
        ret z                   ; Symbol Shift: the game's own
        HLIB_IFF_DI             ; NR $05 through the ports, no interrupt between the selection and the read
        push af
        ld bc,HW_PORT_NEXT_REG_SELECT
        in a,(c)
        ld d,a                  ; the selection as it was
        ld a,0x05
        out (c),a
        inc b
        in a,(c)
        ld e,a
        dec b
        out (c),d               ; put back
        pop af
        HLIB_IFF_EI
        ld a,e                  ; joystick 1: mode = bit 3 : bits 7-6
        rlca
        rlca
        and 3
        bit 3,e
        jr z,.j1
        or 4
.j1:    call kbit
        ld d,a
        ld a,e                  ; joystick 2: bit 1 : bits 5-4
        rrca
        rrca
        rrca
        rrca
        and 3
        bit 1,e
        jr z,.j2
        or 4
.j2:    call kbit
        or d
        ld (k_modes),a          ; bit n: a joystick in mode n (0 Sinclair 2, 1 Kempston 1, 2 cursor, 3 Sinclair 1,
        ld d,0                  ; 4 Kempston 2, 5 MD 1, 6 MD 2, 7 keys)
        ld a,(k_rows)
        rrca
        jr c,.nocaps
        ld hl,t_arrow
        call kmap
        ld a,d
        or a
        jr z,.pads
        ld hl,k_rows
        set 0,(hl)              ; the arrows' Caps
        jr .pads
.nocaps:
        ld a,(k_modes)
        ld hl,t_sin2
        rrca
        jr c,.s2
        ld hl,t_low
.s2:    call kmap
        ld a,(k_modes)
        ld hl,t_sin1
        bit 3,a
        jr nz,.s1
        ld hl,t_cur
.s1:    call kmap
.pads:  ld e,0
        ld a,(k_modes)
        and 0x22
        jr z,.p2
        ld bc,0x001F
        in e,(c)
.p2:    ld a,(k_modes)
        and 0x50
        jr z,.p3
        ld bc,0x0037
        in a,(c)
        or e
        ld e,a
.p3:    ld a,e
        cpl
        ld (k_rows + 8),a       ; the pads, active low like a row
        inc a
        ret z
        ld hl,t_pad
        ; fall into kmap

; kmap: HL = a table of (row in k_rows, its bit, the action's Amstrad key number), 0xFF at its end. Each key held (its
; bit clear) is hidden and the action's key pressed (kpress); D counts them. AF, BC, E, HL lost.
kmap:   ld a,(hl)
        inc a
        ret z
        dec a
        push hl
        ld c,a
        ld b,0
        inc hl
        ld e,(hl)
        inc hl
        ld a,(hl)
        ld hl,k_rows
        add hl,bc
        ld b,a
        ld a,(hl)
        and e
        jr nz,.n
        ld a,(hl)
        or e
        ld (hl),a
        inc d
        ld a,b
        call kpress
.n:     pop hl
        inc hl
        inc hl
        inc hl
        jr kmap

; kbit: A = 0-7 -> A = 1 << A. B lost.
kbit:   ld b,a
        inc b
        xor a
        scf
.b:     rla
        djnz .b
        ret

; kpress: A = an Amstrad key number: the Spectrum key the game's table maps it to held in k_rows. AF, BC, HL lost;
; DE kept.
kpress: ld hl,KEYTAB
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)
        cp 0xFE
        ret z
        ld c,a
        and 7
        ld hl,k_rows
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,c
        rrca
        rrca
        rrca
        and 7
        inc a
        ld b,a
        ld a,0x7F
.s:     rlca
        djnz .s                 ; A = the key's bit clear
!neg_key:
        and (hl)
        ld (hl),a
        ret

; kscan: -> A = the first key held as the game's table writes one (row | bit << 3, row 0 = 0xFEFE), or 0xFF. BC, DE lost.
kscan:  ld bc,0xFEFE
        ld d,0
.r:     in a,(c)
        cpl
        and 0x1F
        jr nz,.k
        inc d
        rlc b
        jr c,.r
        ld a,0xFF
        ret
.k:     ld e,0
.b:     rrca
        jr c,.f
        inc e
        jr .b
.f:     ld a,e
        rlca
        rlca
        rlca
        or d
        ret

; krelease: wait for no key held. AF lost.
krelease:
        xor a
        in a,(0xFE)
        cpl
        and 0x1F
        jr nz,krelease
        ret


; game_l2: Layer 2 as the game shows it (the set-up's, before the start's picture and front end): the screen colour
; plane, its first palette, clipped to the play window, offsets 0, sprites off, Layer 2 in front of the ULA. AF, BC lost.
game_l2:
        nextreg 0x12,L2_BANK
        nextreg 0x13,L2_BANK
        nextreg 0x14,TRANSP
        nextreg 0x16,0
        nextreg 0x17,0
        nextreg 0x43,0
        nextreg 0x68,0
        nextreg 0x1C,1          ; its clip window: the play window, x 0-255, y 0-159 (with the painted panel 0-191)
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        ld a,(v_clip)
        nextreg 0x18,a
        nextreg 0x15,0x00
        ld bc,0x123B
        ld a,2                  ; Layer 2 on (no memory mapping)
        out (c),a
        ret
v_clip: db 159                  ; Layer 2's last line shown: 191 with the painted panel (the build sets it)

; fe_menu: from the update's end at the game's first (v_start), interrupts off: the front end (FRONT_PAGE at slot 0,
; its code at 0) on the menu's own stack, the AY silenced and put back, every register and the NextREG selection kept.
fe_menu:
        ld (v_msp),sp
        ld sp,stack_top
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
        ld bc,HW_PORT_NEXT_REG_SELECT
        in a,(c)
        push af
        pause_sound
        nextreg 0x50,FRONT_PAGE
        call front
        nextreg 0x50,255
        resume_sound
        pop af
        ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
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
        ld sp,(v_msp)
        ret

; the key tables: (row, bit, action). Row 3 = 1 2 3 4 5 (bits 0-4), row 4 = 0 9 8 7 6 (bits 0-4), 8 = the pads.
t_arrow: db 3,0x10,K_LEFT, 4,0x10,K_ADSO, 4,0x08,K_FWD, 4,0x04,K_RIGHT, 0xFF
t_sin2: db 3,0x01,K_LEFT, 3,0x02,K_RIGHT, 3,0x04,K_ADSO, 3,0x08,K_FWD, 3,0x10,K_SPACE, 0xFF
t_low:  db 3,0x01,K_LEFT, 3,0x02,K_RIGHT, 3,0x04,K_ADSO, 3,0x08,K_FWD, 3,0x10,K_LEFT, 0xFF
t_sin1: db 4,0x10,K_LEFT, 4,0x08,K_RIGHT, 4,0x04,K_ADSO, 4,0x02,K_FWD, 4,0x01,K_SPACE, 0xFF
t_cur:  db 4,0x10,K_ADSO, 4,0x08,K_FWD, 4,0x04,K_RIGHT, 4,0x01,K_SPACE, 0xFF
t_pad:  db 8,0x08,K_FWD, 8,0x02,K_LEFT, 8,0x01,K_RIGHT, 8,0x04,K_ADSO, 8,0x10,K_SPACE, 8,0x40,K_ADSO
        db 8,0x20,K_SPACE, 8,0x80,K_SPACE, 0xFF
ven_end:
        ASSERT ven_end <= 0x3D00

; ---- whole-room pictures (2026-12-10): the code page only (past the veneers; 0x3D00 up in the ROM is its font)
        ORG 0x3D00
pics:
v_pics: db 0                    ; 1: whole-room pictures (the build sets it: nexclash/abadia_del_crimen.py)
v_dark: db PAPER                ; the lamp's darkness colour (the build: 0, black, with the pictures)
v_skip: db 0xFF                 ; col_rect's LDIRX: the buffer plane's colour that lets the picture show (the build:
                                ; PAPER with the pictures; without, 0xFF, which no pixel has)
v_proom: db 0xFF                ; the room whose picture the PR pages hold
c_lpg:  db 0                    ; col_rect: the line's Layer 2 page
c_bv:   db 0                    ; bcfill: the colour
v_spp:  dw 0                    ; pic_get / pic_show: the caller's SP
v_speed6: db 0
c_m6:   db 0                    ; pic_get: slot 6's page on entry (sd_room notes it)
c_strips: ds 15                 ; the room's directory entry (sd_room): offset (3), length (2), 5 strips' addresses

; pic_get: the room's picture (local.room.number) into the PR pages unless it is there already: its directory entry
; and its packed strips read from the card into BUF0 and BUF1 (sd_room, SD_PAGE at slot 7), then each of its 5 strips
; (32 lines, 8K) unpacked by dzx0 from the buffers at slots 6 and 7 into its PR page at slot 0; a strip the directory
; leaves out (address 0), or a room the card did not give, the paper. At 28 MHz in a nest window, on the hook stack.
; Every register kept; slots 0, 6 and 7 back.
pic_get:
        push af
        ld a,(v_pics)
        or a
        jp z,.no
        push hl
        ld hl,v_proom
        ld a,(SITE_LOCAL_ROOM_NUMBER)
        cp (hl)
        ld (hl),a
        pop hl
        jp z,.no
        pop af
        ld (v_spp),sp
        ld sp,stack_top
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN v_speed6
        call hlib_nest_open
        call m7in
        nextreg 0x57,SD_PAGE
        ld a,(v_proom)
        call sd_room            ; (a room not read: its strips all paper)
        nextreg 0x56,BUF0
        nextreg 0x57,BUF1
        ld ix,c_strips + 5
        ld bc,(5 << 8) | PR_PAGE
.s:     push bc
        ld a,c
        nextreg 0x50,a
        ld l,(ix+0)
        ld h,(ix+1)
        ld a,h                  ; a strip's address is 0xC000 up: 0, the paper
        or a
        jr z,.blank
        ld de,0
!neg_pget:
        call dzx0
        jr .nx
.blank: ld hl,0
        ld de,1
        ld bc,0x1FFF
        ld (hl),PAPER
        ldir
.nx:    call hlib_debt_tick     ; a room takes longer than a frame: its time counted strip by strip
        inc ix
        inc ix
        pop bc
        inc c
        djnz .s
        nextreg 0x50,255
        ld a,(c_m6)
        nextreg 0x56,a
        call m7out
        xor a
        call hlib_nest_close
        HLIB_SPEED_OUT v_speed6
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_spp)
        ret
.no:    pop af
        ret

; pic_show: the room's picture (pic_get first) into Layer 2's window, all 160 lines. At 28 MHz in a nest window, on
; the hook stack. Every register kept; slots 0 and 7 back.
pic_show:
        push af
        ld a,(v_pics)
        or a
        jp z,.no
        pop af
        call pic_get
        ld (v_spp),sp
        ld sp,stack_top
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN v_speed6
        call hlib_nest_open
        call m7in
        ld bc,(5 << 8) | PR_PAGE
.p:     ld a,c
        nextreg 0x50,a
        add a,SC_PAGE - PR_PAGE
        nextreg 0x57,a
        push bc
        ld hl,0
        ld de,0xE000
        ld bc,0x2000
!neg_pshow:
        ldir
        pop bc
        inc c
        djnz .p
        nextreg 0x50,255
        call m7out
        xor a
        call hlib_nest_close
        HLIB_SPEED_OUT v_speed6
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_spp)
        ret
.no:    pop af
        ret

; attr_body: HL = the game's entry in its window colours table (7D1B: by day or night, by floor), about to be written
; over the window's attributes. With the pictures: night (1 or 3: blue or magenta on black) or day (any other) picks
; Layer 2's 256 colours (PIC_PAL, the night's darker); a change loads them. The unpainted build (v_ula): Layer 2's paper
; and ink (1, 2) the attribute's own, as the original shows them. Every register kept.
attr_body:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN v_speed6
        ld e,(hl)               ; the colours the game writes
        ld a,(v_pics)
        or a
        jr nz,.pics
        ld a,(v_ula)
        or a
        jr z,.x
        call p43w               ; the unpainted build: entry 1 the paper, 2 the ink
        nextreg 0x40,1
        ld a,e
        rrca
        rrca
        rrca
        and 7
        call ulac
        ld a,e
        and 7
        call ulac
        call p43r
        jr .x
.pics:  ld a,e
        cp 1
        jr z,.n
        cp 3
        jr z,.n
        xor a
        jr .m
.n:     ld a,1
.m:     ld hl,v_night
        cp (hl)
        jr z,.x
        ld (hl),a
        add a,a
        add a,HIGH (0xE000 + PIC_PAL)
        ld h,a
        ld l,LOW PIC_PAL
        push hl
        call m7in
        nextreg 0x57,PIC_DIR_PAGE
        call p43w
        nextreg 0x40,0
        pop hl
        ld b,0
.c:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
!neg_night:
        nextreg 0x44,a
        djnz .c
        call p43r
        call m7out
.x:     HLIB_SPEED_OUT v_speed6
        R_SET R_ATTR
        pop hl
        pop de
        pop bc
        pop af
        HLIB_R_OUT
        ret
; p43w: NR 0x43 kept in c_43, then Layer 2's first palette chosen for writing (auto-increment), what is shown kept.
; p43r: NR 0x43 back. AF, BC lost.
p43w:   ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x43
        out (c),a
        inc b
        in a,(c)
        ld (c_43),a
        and 0x0F
        or 0x10
        nextreg 0x43,a
        ret
p43r:   ld a,(c_43)
        nextreg 0x43,a
        ret
; ulac: A = a Spectrum colour 0-7: its 9-bit pair to NR 0x44. AF, HL lost.
ulac:   add a,a
        ld hl,ula9
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)
        nextreg 0x44,a
        inc hl
        ld a,(hl)
        nextreg 0x44,a
        ret
ula9:   db 0x00,0x00, 0x02,0x01, 0xA0,0x00, 0xA2,0x01, 0x14,0x00, 0x16,0x01, 0xB4,0x00, 0xB6,0x01
v_ula:  db 0                    ; 1: the unpainted build (the build sets it)
v_night: db 0                   ; the pictures: 1 while Layer 2 has the night's colours
c_43:   db 0

; hudrow_body: HL = an address in the row of the panel a writer has just written (bank 7 at 0xC000), A = the writer
; (0-7): with the painted panel (v_hud) what it wrote in that row repainted into Layer 2 (HUD_PAGE's at slot 0,
; Layer 2's lines 160-191 at slot 7); without it nothing. Every register kept.
hudrow_body:
        HLIB_R_IN
        push af
        push bc
        push de
        push hl
        ld (c_hudhl),hl         ; (the speed and the time's helpers use HL)
        ld (c_hudw),a
        ld a,(v_hud)
        or a
        jr z,.x
        push ix
        HLIB_SPEED_IN v_speed7
        call hlib_nest_open
        call m7in
        nextreg 0x57,HUD_L2
        nextreg 0x50,HUD_PAGE
        ld hl,(c_hudhl)
        ld a,(c_hudw)
!neg_hud:
        call HUD_ROW
        nextreg 0x50,255
        call m7out
        xor a
        call hlib_nest_close
        HLIB_SPEED_OUT v_speed7
        pop ix
.x:     pop hl
        pop de
        pop bc
        pop af
        push af
        R_SET R_HUD
        pop af
        HLIB_R_OUT
        ret
v_hud:  db 0                    ; 1: the painted panel (the build sets it)
v_speed7: db 0
c_hudhl: dw 0
c_hudw: db 0
c_hudlo: db 0                   ; the writer's span: the first column repainted (HUD_PAGE's row)
c_hudhi: db 0                   ; the first not

; mu_mute / mu_resume: the music's two AYs silent (the pause menu, the front end's start) / their registers back
; (music.mute, music.resume: MUSIC_PAGE at slot 7 for it, slot 7 put back). AF, BC, DE, HL lost; IX kept.
mu_mute:
        ld hl,music.mute
        jr mu_call
mu_resume:
        ld hl,music.resume
mu_call:
        push ix
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x57
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg 0x57,MUSIC_PAGE
        ld de,.back
        push de
        jp (hl)
.back:  pop af
        nextreg 0x57,a
        pop ix
        ret

        INCLUDE "lib/dzx0.inc"
pics_end:
        ASSERT pics_end <= 0x4000

; ---- setup (stub bank, 0xD000): sprite palette, transparency, clip window, every sprite hidden
        ORG 0xD000              ; not-address: the loader stub's own setup origin
setup:  ld a,(HOLD_HANDLE)       ; NEXLOAD's handle of the .nex, kept open for the rooms (the header asks for it here,
        inc a                   ; with the pictures; else the build's 0xFF stays: none) into the read routine's page,
        jr z,.nh                ; mapped at slot 1 for it
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x51
        out (c),a
        inc b
        in e,(c)
        nextreg 0x51,SD_PAGE
        ld a,(HOLD_HANDLE)
!setup_h:
        ld (sd_handle - sd_page + 0x2000),a
        ld a,e
        nextreg 0x51,a
.nh:    call hold                ; the tape's loading picture held, left on show (abadia_hold.inc)
        nextreg 0x43,0x14       ; Layer 2's first palette written, auto-increment (the second still shown: the picture)
        nextreg 0x40,0
        ld hl,pal
        ld b,6                  ; 0 black, 1 the window's paper, 2 its ink: 9-bit pairs (a true grey needs blue's
.c:     ld a,(hl)               ; low bit: the Enhanced build's dark-grey background, Jon 2026-12-09)
        inc hl
        nextreg 0x44,a
        djnz .c
        nextreg 0x40,3          ; the painted colours, 9-bit, from entry 3 (pal9: their count, then two bytes each)
        ld hl,pal9
        ld b,(hl)
        inc hl
        ld a,b
        or a
        jr z,.n9
.c9:    ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .c9
.n9:    nextreg 0x43,0x04       ; the hold's palette still shown (game_l2 shows the first when the front end ends)
        xor a
.h:     nextreg 0x34,a          ; every sprite hidden: none is used
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ret                     ; the picture stays on show: the front end sets the game's Layer 2 (game_l2) as it ends
pal:    db 0x00,0x00, 0x02,0x01, 0xB4,0x00   ; 0 black; 1 the window's blue, 2 its yellow (9-bit pairs: as 8-bit
                                ; writes give them, blue's low bit = B1 OR B0)
        INCLUDE "abadia_hold.inc"
setup_end:
        ASSERT setup_end + 1 + 2 * 255 <= HOLD_DATA      ; the painted palette appended, then the hold's data
pal9    EQU setup_end           ; the engine appends the painted palette here: a count, then 9-bit pairs

        SAVEBIN "abadia_page.bin",page,page_end-page
        SAVEBIN "abadia_ven.bin",ven,ven_end-ven
        SAVEBIN "abadia_pics.bin",pics,pics_end-pics
        SAVEBIN "abadia_setup.bin",setup,setup_end-setup

; ---- the front end (its own page: FRONT_PAGE at slot 0 while fe_menu runs it)
        ORG 0x0000              ; not-address: the front end's page at slot 0
fe_page:
        INCLUDE "abadia_front.inc"
fe_page_end:
        ASSERT front == 0
        ASSERT fe_page_end <= FRONT_DATA
        SAVEBIN "abadia_front.bin",fe_page,fe_page_end-fe_page

; ---- the painted panel (2026-12-10): its own page, HUD_PAGE at slot 0 while it runs. The engine fills in from
; HUD_ROWS: for each of the panel's 32 lines the count of bytes the game draws there and the address of their records;
; then the records, each the byte's column, then for each of its 8 pixels the colour a clear bit shows and the colour
; a set bit shows (Layer 2 palette numbers).
HUD_ROWS EQU 0x0200
        ORG 0x0000              ; not-address: the panel's page at slot 0
hud_page:
        MODULE hud
; row: HL = an address in a row of the panel the game has just written (bank 7 at 0xC000, so 0xD080-0xD7FF), A = the
; writer (0-7), Layer 2's lines 160-191 at slot 7: the bytes that writer wrote in that row repainted (its span, from
; HL's column: SPANS). Any other address, or bank 7 not at 0xC000: nothing. (The game's note of its bank, not NextREG
; 0x56: the same on the Next and in every model of it.) AF, BC, DE, HL, IX lost; no stack but the call's.
row:    add a,a
        ld e,a
        ld d,0
        ld ix,SPANS
        add ix,de
        ld a,l
        and 31
        add a,(ix+0)            ; the span's first column, from HL's
        ld (c_hudlo),a
        add a,(ix+1)            ; and its length
        ld (c_hudhi),a
        ld a,h
        and 0xF8
        cp 0xD0
        ret nz
        ld a,l
        cp 0x80
        ret c
        ld a,(G_PAGED)
        cp 7                    ; bank 7 at 0xC000 (the game's own note of it)
        ret nz
        ld a,l
        and 0x60
        rrca
        rrca
        ld c,a                  ; (the character row - 20) x 8
        ld a,h
        and 7
        or c                    ; the panel's line, 0-31
        ld c,a
        ld a,l
        and 0xE0
        ld l,a                  ; HL: the line's first byte
        ld a,c
; bytes: HL = the panel line's first screen byte (as mapped), A = the line (0-31), c_hudlo to c_hudhi - 1 the columns
; (the code page's), Layer 2's
; lines 160-191 at slot 7: each byte the game draws there repainted, a pixel the colour its bit gives (the records
; are in column order). AF, BC, DE, HL, IX lost.
bytes:  push hl
        pop ix                  ; IX: the line's first screen byte
        ld e,a
        add a,0xE0
        ld d,a                  ; D: the line in Layer 2 (slot 7)
        ld a,e
        add a,a
        add a,e
        ld l,a
        ld h,HIGH HUD_ROWS      ; HL: the line's entry
        ld b,(hl)
        ld a,b
        or a
        ret z
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                  ; HL: its first record
.e:     ld a,(c_hudhi)
        ld c,a
        ld a,(hl)               ; the byte's column
        cp c
        ret nc                  ; past the span: done
        ld a,(c_hudlo)
        ld c,a
        ld a,(hl)
        cp c
        jr c,.skip
        inc hl
        push hl
        ld c,a
        ld a,ixl
        or c
        ld l,a
        ld a,ixh
        ld h,a
        ld a,c
        ld c,(hl)               ; the byte the game shows
        add a,a
        add a,a
        add a,a
        ld e,a                  ; DE: its first pixel in Layer 2
        pop hl
        REPT 8
        ld a,(hl)               ; a clear bit's colour
        inc hl
        rlc c
        jr nc,$+3
        ld a,(hl)               ; a set bit's
        ld (de),a
        inc hl
        inc e
        ENDR
        djnz .e
        ret
.skip:  ld a,l                  ; before the span: the next record
        add a,17
        ld l,a
        jr nc,.n
        inc h
.n:     djnz .e
        ret
; each writer's span (hudrow_body's A): its first column from HL's, and how many it writes in a row
SPANS:  db 0,1                  ; 77B3 the font printer: the character's byte
        db -1,15                ; 782A the message line's scroll: 15 bytes one to the left
        db 0,16                 ; 8FF5 its clear
        db 0,2                  ; 91FF an inventory slot
        db 0,2                  ; 9246 an object's icon
        db -1,6                 ; 94E1 the hour's name's scroll
        db 0,1                  ; 95DE the day's numeral
        db 0,1                  ; 965D the obsequium bar, a byte down a column
        ENDMODULE
hud_page_end:
        ASSERT hud_page_end <= HUD_ROWS
        SAVEBIN "abadia_hud.bin",hud_page,hud_page_end-hud_page

; ---- the rooms from the card (2026-12-10; owner: "the sd card room stream is needed for this release ... fully
; accessible to everyone"): the rooms' packed pictures are the .nex's tail (the build appends them, a 1MB Next keeps
; only their directory). The header asks NEXLOAD to keep the file open and write its handle at HOLD_HANDLE; the setup
; copies it to sd_handle. This page is at slot 7 while pic_get reads a room: in a call to NextZXOS's esxDOS API (RST 8)
; the card's ROM and RAM replace slots 0 and 1, so the code and its stack are here, with the 48K ROM itself selected
; (the alternate ROM off) and interrupts off (the game's handler, in slots 2-5, and its veneers). A frame interrupt
; that came meanwhile is latched (NR 0xC8) and serviced after, through the game's own IM 2 vector (tid_layer2's way).
        ORG 0xE000              ; not-address: SD_PAGE at slot 7
sd_page:
; sd_room: A = the room -> c_strips (the code page): its directory entry (PIC_DIR_PAGE at slot 6); then its packed
; strips read into BUF0 and, past 8K, BUF1 (each at slot 6 as it is read; c_strips' addresses: BUF0 at slot 6, BUF1
; at 7). Carry: not read (no handle, the card's error, fewer bytes): its strips all paper, v_proom 0xFF (read again
; next time). c_m6 = slot 6's page on entry. Slot 6 changed; AF, BC, DE, HL, IX lost.
sd_room:
        ld (sd_spp),sp
        ld sp,sd_stack_top
        ld e,a
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x56
        out (c),a
        inc b
        in a,(c)
        ld (c_m6),a
        nextreg 0x56,PIC_DIR_PAGE
        ld l,e
        ld h,0
        ld d,h
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        or a
        sbc hl,de               ; x 15
        ld de,0xC000
        add hl,de
        ld de,c_strips
        ld bc,15
        ldir
        ld hl,(c_strips + 3)    ; its packed length: 0, no picture (its strips all paper)
        ld a,h
        or l
        jr z,.ok
        ld a,(sd_handle)
        inc a
        jr z,.bad               ; 0xFF: no file (NEXLOAD wrote no handle)
        ld hl,(sd_tail)         ; its offset in the file: the tail's, plus its own in the tail
        ld de,(c_strips)
        add hl,de
        ld (sd_off),hl
        ld hl,(sd_tail + 2)
        ld a,(c_strips + 2)
        ld e,a
        ld d,0
        adc hl,de
        ld (sd_off + 2),hl
        ld hl,(c_strips + 3)
        ld de,0x2000
        or a
        sbc hl,de               ; HL = what is past 8K (NC), or all of it fits one
        jr nc,.two
        ld bc,(c_strips + 3)
        ld a,BUF0
        call sd_piece
        jr c,.bad
        jr .ok
.two:   ld (sd_rest),hl
        ld bc,0x2000
        ld a,BUF0
        call sd_piece
        jr c,.bad
        call hlib_debt_tick     ; (its time so far: one frame wrap at most between readings)
        ld bc,(sd_rest)
        ld a,b
        or c
        jr z,.ok                ; exactly 8K
        ld hl,(sd_off)          ; the rest from 8K on, into BUF1
        ld de,0x2000
        add hl,de
        ld (sd_off),hl
        ld hl,(sd_off + 2)
        ld de,0
        adc hl,de               ; the carry into the high word
        ld (sd_off + 2),hl
        ld a,BUF1
        call sd_piece
        jr c,.bad
.ok:    or a
.out:   ld sp,(sd_spp)
        ret
.bad:   ld hl,c_strips + 5      ; not read: every strip paper
        ld b,10
.z:     ld (hl),0
        inc hl
        djnz .z
        ld a,0xFF
        ld (v_proom),a          ; and read again next time
        scf
        jr .out

; sd_piece: BC bytes (1 to 8K) from the file at sd_off into page A through slot 6 (0xC000): F_SEEK, then F_READ.
; Interrupts off for the calls; a frame interrupt latched meanwhile serviced after, if they were on. Carry: the card's
; error, or fewer bytes. AF, BC, DE, HL, IX lost.
sd_piece:
        nextreg 0x56,a
        ld (sd_len),bc
        HLIB_IFF_DI             ; P/V: the caller's IFF
        push af
        nextreg 0xC8,1          ; the frame interrupt's latch cleared: set from here on, one came while they were off
        ld a,0x0A
        call sd_nr
        ld (sd_0a),a
        or 0x10
        nextreg 0x0A,a          ; DivMMC automap on: RST 8 maps the card's ROM and RAM in
        ld a,0x8C
        call sd_nr
        ld (sd_8c),a
        ld a,0x50
        call sd_nr
        ld (sd_50),a
        ld a,0x51
        call sd_nr
        ld (sd_51),a
        nextreg 0x8C,0          ; the alternate ROM off: the 48K ROM itself, as the API wants it
        nextreg 0x50,0xFF
        nextreg 0x51,0xFF
        ld a,(sd_handle)        ; F_SEEK: A = handle, BCDE = offset, IXL = 0 (from the start)
        ld bc,(sd_off + 2)
        ld de,(sd_off)
        ld ix,0
        rst 8
        db 0x9F
        jr c,.done
        ld a,(sd_handle)        ; F_READ: A = handle, IX = where, BC = bytes -> BC = bytes read
        ld ix,0xC000
        ld bc,(sd_len)
!neg_sdread:
        rst 8
        db 0x9D
        jr c,.done
        ld hl,(sd_len)
        or a
        sbc hl,bc
        jr z,.done              ; all of them (NC)
        scf
.done:  push af                 ; the result
        ld a,(sd_0a)            ; automap off, the alternate ROM and slots 0 and 1 back
        nextreg 0x0A,a
        ld a,(sd_8c)
        nextreg 0x8C,a
        ld a,(sd_50)
        nextreg 0x50,a
        ld a,(sd_51)
        nextreg 0x51,a
        ld a,0xC8
        call sd_nr
        pop hl                  ; the result
        pop de                  ; the caller's IFF: E's P/V (bit 2)
        push hl
        and 1
        jr z,.ei                ; no frame interrupt while they were off
        nextreg 0xC8,1
        bit 2,e
        jr z,.res               ; they were off: the game was not taking it
        ld a,(v_speed6)         ; the game's handler at the game's speed, as if its interrupt came now: through I's
        nextreg 0x07,a          ; vector, interrupts off; it returns to .back with them on (its EI). On the caller's
        ld (sd_svp),sp          ; stack (the code page): the music's hook in it maps its own page at slot 7, over ours
        ld sp,(sd_spp)
        ld hl,.back
        push hl
        ld a,i
        ld h,a
        ld l,0xFF
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
!sd_isr:
        jp (hl)
.back:  ld sp,(sd_svp)
        nextreg 0x07,3
        jr .res
.ei:    push de
        pop af
        HLIB_IFF_EI
.res:   pop af                  ; the result
        ret

; sd_nr: A = NextREG A. BC lost.
sd_nr:  ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
        inc b
        in a,(c)
        ret

; ---- the figures' copies (the reflection: fcopy_body, fcol, mirror_body), here at slot 7 while they are used
; fslot_put: HL = a copy's source, DE its address, BC its length, IX its figure's record: noted in the slot with that
; address, else in the other in turn (v_fnext). AF, BC, DE, HL lost.
fslot_put:
        push hl
        push bc
        ld hl,v_fslot
        call fslot_is
        jr z,.got
        ld hl,v_fslot + 8
        call fslot_is
        jr z,.got
        ld a,(v_fnext)
        xor 1
        ld (v_fnext),a
        ld hl,v_fslot
        jr z,.got
        ld hl,v_fslot + 8
.got:   ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        pop bc
        pop de
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),c
        inc hl
        ld (hl),b
        inc hl
        ld a,(ix+5)
        ld (hl),a
        inc hl
        ld (hl),0
        ret
; fslot_is: Z if slot HL's copy starts at DE. AF lost.
fslot_is:
        ld a,(hl)
        cp e
        ret nz
        inc hl
        ld a,(hl)
        dec hl
        cp d
        ret
; fslot_flip: HL = an address: the slot whose copy starts there, mirrored in place, has its order flipped. AF, BC, DE,
; HL lost.
fslot_flip:
        ex de,hl
        ld hl,v_fslot
        call .f
        ld hl,v_fslot + 8
.f:     call fslot_is
        ret nz
        ld bc,7
        add hl,bc
        ld a,(hl)
        xor 1
        ld (hl),a
        ret
; fslot_in: DE = an address below 0xC000 -> Z if it lies in a noted copy: DE = the bank-4 byte it copies (a mirrored
; copy's byte in row r, column k is its source's in row r, column C - 1 - k: offset + C - 1 - 2k), A = 1 if mirrored;
; NZ: none. AF, BC, HL lost (DE too on Z).
fslot_in:
        ld hl,v_fslot
        call .t
        ret z
        ld hl,v_fslot + 8
.t:     ld a,e                  ; BC = the offset in this copy
        sub (hl)
        ld c,a
        inc hl
        ld a,d
        sbc a,(hl)
        ld b,a
        inc hl
        jr c,.no                ; before it
        push hl
        inc hl
        inc hl
        ld a,c
        sub (hl)
        inc hl
        ld a,b
        sbc a,(hl)
        pop hl
        jr nc,.no               ; past it
        ld e,(hl)               ; DE = its source
        inc hl
        ld d,(hl)
        ld a,l                  ; HL: its source's high byte (+3) -> its bytes a row (+6)
        add a,3
        ld l,a
        ld b,(hl)               ; its bytes a row
        inc hl
        ld a,b
        or a
        jr z,.no
        ld a,(hl)
        or a
        ld h,a                  ; H = mirrored
        jr z,.add
        ld a,c                  ; its column: the offset mod its bytes a row
.dv:    sub b
        jr nc,.dv
        add a,b
        ld l,a
        ld a,c
        add a,b
        dec a
        sub l
        sub l
        ld c,a
.add:   ld a,e
        add a,c
        ld e,a
        jr nc,.nc
        inc d
.nc:    ld a,h
        cp a                    ; Z
        ret
.no:    or 1
        ret
v_fslot: ds 16                  ; the figure copies noted (fcopy_body, the reflection): 2 x (address, source in bank 4,
                                ; length, bytes a row, mirrored)
v_fnext: db 1                   ; the slot the next new copy takes: the other one in turn

sd_handle: db 0xFF              ; the file's handle (the setup copies NEXLOAD's); 0xFF: none
sd_tail: dd 0                   ; the tail's offset in the file (the build writes it)
sd_off: dd 0                    ; the piece's offset in the file
sd_len: dw 0                    ; its length
sd_rest: dw 0                   ; a room's bytes past 8K
sd_spp: dw 0                    ; the caller's SP
sd_svp: dw 0                    ; ours while the game's handler runs on the caller's
sd_0a:  db 0                    ; NR 0x0A, 0x8C, 0x50, 0x51 as the call found them
sd_8c:  db 0
sd_50:  db 0
sd_51:  db 0
sd_stack: ds 512                ; the card's API's own use of the caller's stack, and the game's handler (26 bytes)
sd_stack_top:
sd_page_end:
        ASSERT sd_page_end <= 0x10000
        SAVEBIN "abadia_sd.bin",sd_page,sd_page_end-sd_page

; ---- the music (2026-12-10; owner: "wheres the music? that should be an option in the nxc menu", the "Music" line
; starting ON): the parchment themes at the start and the end (David Canadas's, from the remake, by permission), the
; four pieces written for the game (Night and Compline, the church hours, Terce, None). Each song is the AY register
; stream it was composed and approved with, for the Next's second and third AY (TurboSound; the game keeps the first):
; in chunks of up to 1024 frames, each packed alone (zx0) and opening with every register, so a song starts, loops and
; changes at a chunk; the chunk being played is unpacked into MU_BUF. One frame a frame: from the game's interrupt (its
; CALL 4B30, h_music) and from the front end (fe_music). This page is at slot 7 while it plays; a chunk's stream at 6.
MUSIC_PAGE EQU 89
R_FCOPY EQU 115                 ; fcopy_body's R (the verifier's R check says)
R_MUSIC EQU 71                  ; music.game's R: what makes R at 0x4B30 the original's (the verifier's R check says)
SONG_INTRO EQU 0                ; the songs: the directory's order (the engine's MUSIC_SONGS)
SONG_FINAL EQU 1
MU_SONGS EQU 6
MU_BUF  EQU 0xE600              ; the chunk being played, unpacked (6,422 bytes at most: the engine checks)
G_HOUR  EQU SITE_LOCAL_HOUR
G_OVER  EQU SITE_LOCAL_GAME_OVER
G_SOUND EQU SITE_LOCAL_SOUND_ENTRY
        ORG 0xE000              ; not-address: MUSIC_PAGE at slot 7
mu_page:
        MODULE music
; game: a frame of the music the game wants: the end's once it is over, else the hour's. In the game's interrupt (its
; handler touches slots 2-5 only), at the game's clock. Every register but AF kept (AF' never used: the interrupt may
; come anywhere); slot 6 back; R = R here + R_MUSIC at the meeting point (0x4B30), its own copy (the interrupt may come
; inside another hook, whose HLIB_V_R it must not touch).
game:   ld (m1),a               ; slot 1's page as the interrupt found it
        ld a,r
        ld (r_in),a
        ld (spp),sp
        ld sp,stack_top
        push bc
        push de
        push hl
        push ix
        ld a,(G_OVER)
        or a
        ld a,SONG_FINAL
        jr nz,.w
        ld a,(G_HOUR)
        cp 7
        jr c,.h
        xor a
.h:     ld hl,hours
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,(hl)
.w:     push af                 ; in the game's own code (no hook running), a nest window: the music's time is not
        ld a,(m1)               ; the game's (inside the update's pace window it would count as the game's work) and
        inc a                   ; the debt pays it back; inside a hook, that hook's window has it
        jr nz,.in
        call hlib_nest_open
        pop af
        call frame
        ld a,12                 ; the veneer's own part at the game's clock, unmeasured (1/16 lines)
        call hlib_nest_close
        jr .r
.in:    pop af
        call frame
.r:     ld a,(r_in)             ; R at the meeting point: R here + R_MUSIC, bit 7 kept
        ld b,a
        add a,R_MUSIC & 0x7F
        and 0x7F
        ld c,a
        ld a,b
        and 0x80
        or c
        ld (r_out),a
        pop ix
        pop hl
        pop de
        pop bc
        ld sp,(spp)
        ld a,(r_out)
        ld r,a
        ret
; fe: a frame of the intro's music (the front end runs with interrupts off). AF, BC, DE, HL lost.
fe:     ld (spp),sp
        ld sp,stack_top
        push ix
        ld a,SONG_INTRO
        call frame
        pop ix
        ld sp,(spp)
        ret

; frame: A = the song wanted: a frame of it (from its start if another was playing). Slot 6 back; at the caller's
; clock (28 MHz: h_music and the front end). AF, BC, DE, HL, IX lost.
frame:  ld e,a
        ld a,(on)
        or a
        ret z                   ; the Music line OFF: never a sound
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,0x56
        out (c),a
        inc b
        in a,(c)
        ld (m6),a
        ld a,(ts)               ; TurboSound on, once (the stub's peripheral write leaves it off)
        or a
        jr nz,.t
        dec b
        ld a,0x08
        out (c),a
        inc b
        in a,(c)
        or 0x02
        nextreg 0x08,a
        ld a,1
        ld (ts),a
.t:     ld a,(song)
        cp e
        ld a,e
        call nz,start
        ld hl,(ptr)
        ld bc,0xFFFD
        ld a,0xFE               ; AY 2 (both channels on)
        out (c),a
        ld ix,sh2
        call chip
        ld bc,0xFFFD
        ld a,0xFD               ; AY 3
        out (c),a
        ld ix,sh3
        call chip
        ld bc,0xFFFD
        ld a,0xFF               ; AY 1 again: the game's (its own register latch untouched)
        out (c),a
        ld (ptr),hl
        ld hl,(left)
        dec hl
        ld (left),hl
        ld a,h
        or l
        call z,next
        ld a,(m6)
        nextreg 0x56,a
        ret

; chip: HL = a frame's part for the chip selected: a mask of the registers written (2 bytes, bit n = register n), then
; each one's value; IX = its shadow (registers 0-13). -> HL past it. AF, BC, DE, IX lost.
chip:   ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        xor a
.r:     ld (rn),a
        srl d
        rr e
        jr nc,.n
        ld bc,0xFFFD
        out (c),a
        ld b,0xBF
        ld a,(hl)
        out (c),a
        ld (ix+0),a
        inc hl
.n:     inc ix
        ld a,(rn)
        inc a
        cp 14
        jr nz,.r
        ret

; start: A = a song: its first chunk. AF, BC, DE, HL lost.
start:  ld (song),a
        xor a
        ld (chunk),a
        jr unpack
; next: the song's next chunk, or after its last the one its loop starts in. AF, BC, DE, HL lost.
next:   ld a,(chunk)
        inc a
        ld hl,(entry)
        cp (hl)                 ; its count
        jr c,.k
        inc hl
        ld a,(hl)               ; its loop's chunk
.k:     ld (chunk),a
; unpack: chunk (chunk) of song (song) into MU_BUF: its directory entry (page, address at slot 6, frames).
unpack: ld a,(song)
        add a,a
        add a,a                 ; x 4: count, loop chunk, the chunk table's address
        ld hl,dir
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld (entry),hl
        inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,(chunk)
        ld l,a
        ld h,0
        ld c,l
        ld b,h
        add hl,hl
        add hl,hl
        add hl,bc               ; x 5
        add hl,de
        ld a,(hl)
        nextreg 0x56,a
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        ld (left),bc
        ex de,hl
        ld de,MU_BUF
        ld (ptr),de
!neg_music:
        call dzx0
        ret

; mute: AY 2 and 3 silent (the pause menu: interrupts off, the stream stops); resume: their registers 0-12 as the
; stream left them (13, the envelope's shape, would restart it). Neither before the music has turned TurboSound on
; (until then a chip's select would be a register's on the game's AY, and the two are silent). At slot 7. AF, BC, DE,
; HL, IX lost.
mute:   ld a,(ts)
        or a
        ret z
        ld a,0xFE
        call .m
        ld a,0xFD
.m:     ld bc,0xFFFD
        out (c),a
        ld e,8
.v:     ld bc,0xFFFD
        out (c),e
        ld b,0xBF
        xor a
        out (c),a
        inc e
        ld a,e
        cp 11
        jr nz,.v
        ld bc,0xFFFD
        ld a,0xFF
        out (c),a
        ret
resume: ld a,(ts)
        or a
        ret z
        ld a,0xFE
        ld ix,sh2
        call .c
        ld a,0xFD
        ld ix,sh3
        call .c
        ld bc,0xFFFD
        ld a,0xFF
        out (c),a
        ret
.c:     ld bc,0xFFFD
        out (c),a
        xor a
.r:     ld (rn),a
        ld bc,0xFFFD
        out (c),a
        ld b,0xBF
        ld a,(ix+0)
        out (c),a
        inc ix
        ld a,(rn)
        inc a
        cp 13
        jr nz,.r
        ret

        INCLUDE "lib/dzx0.inc"

on:     db 1                    ; the Music line: 1 ON (the build), 0 OFF (its toggle's set)
hours:  db 2, 3, 4, 3, 5, 3, 2  ; the hour's song: Night, Prime, Terce, Sext, None, Vespers, Compline
song:   db 0xFF                 ; the song playing (0xFF: none yet)
chunk:  db 0
entry:  dw 0                    ; its directory entry
ptr:    dw 0                    ; the next frame's part in MU_BUF
left:   dw 0                    ; frames left in the chunk
ts:     db 0                    ; TurboSound turned on
m6:     db 0
m1:     db 0                    ; game: slot 1's page as the interrupt found it
r_in:   db 0                    ; R at game's entry
r_out:  db 0                    ; and at its exit
rn:     db 0                    ; chip / resume: the register
spp:    dw 0
sh2:    ds 14                   ; AY 2's and AY 3's registers as the stream left them
sh3:    ds 14
stack:  ds 48
stack_top:
dir:    ds 4 * MU_SONGS         ; the engine fills it: for each song its chunks' count, its loop's chunk, its chunk
                                ; table's address (here): for each chunk its page, address at slot 6 and frames
        ENDMODULE
mu_page_end:
        ASSERT mu_page_end <= MU_BUF - 512   ; room for the chunk tables
        SAVEBIN "abadia_music.bin",mu_page,mu_page_end-mu_page

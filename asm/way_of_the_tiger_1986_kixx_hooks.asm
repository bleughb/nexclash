; Way of the Tiger (Kixx, 48K) - the two fighters as 16 x 16 hardware sprites. Facts and design: games/way_of_the_tiger_1986_kixx.md.
; The game composes the play area in a back buffer in screen layout (SITE_BUFFER_BASE = screen y 0-127): each frame it
; restores the far scenery, clears the rest, draws scenery objects and the fighters through ONE part plotter
; (SITE_LOCAL_FIGURE_PART), then SITE_LOCAL_COPIER_BAND copies buffer rows y 32-127 to the screen.
; h_part: a fighter's part (entered through SITE_LOCAL_FIGURE_PLAYER = the player; from any caller but the scenery loop =
; the opponent) is drawn by a copy of the plotter's body (the game's own index, position and column routines) twice:
; once with plane 0 (this page, 0x00 before the frame) mapped at MMU slot 1, once with plane 1 (page PAGE_B, 0xFF) mapped
; there; the position's buffer page is moved to the plane's (B - BUF_PLANE). The original's buffer is then
; (buffer AND plane 1) OR plane 0, and the live buffer keeps the scenery. Scenery parts keep the original path.
; h_copy: plane 0 as sprites (a tile = a sprite, the palette bank of the figure type that drew there last), the figures'
; paper out of the buffer (buffer AND plane 1), planes cleared, then the game's copier.
; h_window: every message / menu window hides the sprites (design default 5).
; Memory: PAGE_A (plane 0 + code + state) is at MMU slot 1 for the whole game; PAGE_B holds plane 1 and the same code
; (the code runs while either is mapped). Interrupts are off wherever a hook runs (the game runs DI).

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

PAGE_A  EQU 24                  ; not-address: Next page of plane 0, the code and the state (bank 12, first half)
PAGE_B  EQU 25                  ; not-address: Next page of plane 1 and a copy of the code (bank 12, second half)
PLANE   EQU 0x2000              ; not-address: the plane in either page: 0x1000 bytes, the buffer's layout
BUF_PLANE EQU (SITE_BUFFER_BASE - PLANE) >> 8   ; not-address: buffer page - plane page
NSPR    EQU 40                  ; not-address: sprites at most
NOWNER  EQU 90                  ; not-address: 6 tile rows x 15 tile columns (y 32-127, bytes 1-30)

NIBTAB  EQU 0x3800              ; not-address: nibble -> two pattern bytes
V_LATCH EQU 0x3820              ; not-address: the caller's speed
V_TYPE  EQU 0x3821              ; 1 = the next part is the player's (h_player)
V_OWN   EQU 0x3822              ; the figure type + 1 of the part being drawn
V_BC    EQU 0x3823              ; word: the part's first plane address
V_P     EQU 0x3825              ; the back half's first pattern
V_N     EQU 0x3826              ; sprites made this frame
V_TR    EQU 0x3827
V_TC    EQU 0x3828
V_Y     EQU 0x3829              ; screen y of the tile row
V_PA    EQU 0x382A              ; word: plane address of the tile
V_PTR   EQU 0x382C              ; word: attribute table pointer
V_OWNP  EQU 0x382E              ; word: owner map pointer
HLIB_V_DB EQU 0x3830            ; word (hlib_commit)
V_OVER  EQU 0x3832              ; tiles not shown (more than NSPR), a counter
V_FIGS  EQU 0x3833              ; 1 once a fighter's part is in the planes this frame
HLIB_V_PACE EQU 0x38A0          ; 26 bytes: hlib_pace's state (hlib_commit's beam wait needs it; not called)
HLIB_PACE_NL EQU 312            ; not-address: lines a frame, 48K
HLIB_PACE_LEAN EQU 1            ; not-address: no pace window used (pacing is open: RESUME.md)
OWNER   EQU 0x3840              ; NOWNER bytes: 0 = none, else the figure type + 1
ATTRS   EQU 0x3900              ; NSPR x 5 attribute bytes
HLIB_DB_HALF EQU 64             ; not-address: 4-bit patterns in a half
HLIB_DB_SPR0 EQU 0              ; not-address: the first sprite number

        ORG 0x3000
; ---- SITE_LOCAL_FIGURE_PART: JP h_part (over PUSH IY / LD HL,..) --------------------------------------------------------
h_part: HLIB_SPEED_IN V_LATCH
        push af
        push hl
        ld a,(V_TYPE)
        or a
        jr nz,part_fig           ; entered through h_player
        ld hl,4
        add hl,sp               ; the return address
        ld a,(hl)
        cp low (SITE_LOCAL_OBJECTS_PART_CALL + 3)
        jr nz,part_opp
        inc hl
        ld a,(hl)
        cp high (SITE_LOCAL_OBJECTS_PART_CALL + 3)
        jr z,part_orig          ; a scenery object
part_opp: ld a,2
part_fig: ld (V_OWN),a
        ld a,(SITE_LOCAL_FIGURE_VARS + 1)
        and 0x80
        jr nz,part_orig         ; y 128 or more: not in the planes (never seen; the original path)
        xor a
        ld (V_TYPE),a
        inc a
        ld (V_FIGS),a
        pop hl
        pop af
        call body               ; plane 0 (PAGE_A is mapped)
        nextreg 0x51,PAGE_B
        call body               ; plane 1
        nextreg 0x51,PAGE_A
neg_map: ld a,b
        add a,BUF_PLANE         ; B back to the buffer's page, as the original leaves it
        ld b,a
        push bc
        push de
        push hl
        call mark_owner
        pop hl
        pop de
        pop bc
        HLIB_SPEED_OUT V_LATCH
        jp SITE_LOCAL_FIGURE_TAIL       ; the routine's own end, once (A and F are set there)
part_orig: xor a
        ld (V_TYPE),a
        ld a,(V_FIGS)
        or a
        jr z,part_buf
        ld a,(SITE_LOCAL_FIGURE_VARS + 1)
        and 0x80
        jr nz,part_buf
        pop hl                  ; a scenery part drawn after a fighter: the planes take it too (the game's depth)
        pop af
        push af
        push hl
        push bc
        push de
        push ix
        exx
        push bc
        push de
        push hl
        exx
        call body
        nextreg 0x51,PAGE_B
        call body
        nextreg 0x51,PAGE_A
        exx
        pop hl
        pop de
        pop bc
        exx
        pop ix
        pop de
        pop bc
part_buf: pop hl
        pop af
        HLIB_SPEED_OUT V_LATCH
        push iy
        ld hl,0
        jp SITE_LOCAL_FIGURE_PART + 5

; The plotter's body (SITE_LOCAL_FIGURE_PART + 2 up to its tail), its position moved into the plane at slot 1.
body:   push iy
        ld hl,0
        ld (SITE_LOCAL_FIGURE_FLIP_OPERAND),hl
        ld a,(SITE_LOCAL_FIGURE_VARS + 2)
        push af
        ld hl,(SITE_LOCAL_FIGURE_GFX_OPERAND)
        call SITE_LOCAL_FIGURE_INDEX
        ld hl,(SITE_LOCAL_FIGURE_VARS)
        call SITE_LOCAL_FIGURE_POSITION
neg_pl: ld a,b
        sub BUF_PLANE
        ld b,a
        ld (V_BC),bc
        pop af
        bit 7,a
        ld d,5
        jr nz,.flip
        ld a,(SITE_LOCAL_FIGURE_VARS)
        sub 0x11
.c1:    push bc
        push de
        push ix
        cp 0x7B
        push af
        exx
        ld bc,0
        exx
        call c,SITE_LOCAL_FIGURE_COLUMN
        pop af
        pop ix
        ld de,6
        add ix,de
        add a,4
        pop de
        pop bc
        inc c
        dec d
        jr nz,.c1
        pop iy
        ret
.flip:  ld hl,0x7E6F            ; not-address: the mirror code (LD L,A / LD A,(HL)) the original stores
        ld (SITE_LOCAL_FIGURE_FLIP_OPERAND),hl
        ld a,c
        add a,4
        ld c,a
        ld a,(SITE_LOCAL_FIGURE_VARS)
        add a,3
.c2:    push bc
        push de
        push ix
        cp 0x7F
        push af
        exx
        ld bc,0
        exx
        call c,SITE_LOCAL_FIGURE_COLUMN
        pop af
        pop ix
        ld de,6
        add ix,de
        sub 4
        pop de
        pop bc
        dec c
        dec d
        jr nz,.c2
        pop iy
        ret

; The tiles the part can reach (6 bytes from its first column, 56 rows from its first row) take the figure type.
mark_owner:
        ld bc,(V_BC)
        ld a,b
        and 8
        add a,a
        add a,a
        add a,a
        ld e,a
        ld a,c
        and 0xE0
        rrca
        rrca
        or e
        ld e,a
        ld a,b
        and 7
        or e
        ld e,a                  ; E = y
        add a,23                ; the last row - 32
        srl a
        srl a
        srl a
        srl a
        cp 6
        jr c,.r1
        ld a,5
.r1:    ld d,a                  ; D = the last tile row
        ld a,e
        sub 32
        jr nc,.r0
        xor a
.r0:    srl a
        srl a
        srl a
        srl a
        ld e,a                  ; E = the first tile row
        ld a,c
        and 0x1F
        ld h,a
        add a,4
        srl a
        cp 15
        jr c,.c1
        ld a,14
.c1:    ld l,a                  ; L = the last tile column
        ld a,h
        or a
        jr z,.c0
        dec a
.c0:    srl a
        cp l
        jr c,.c0k
        ld a,l
.c0k:   ld h,a                  ; H = the first tile column
.row:   push hl
        ld a,e
        add a,a
        add a,a
        add a,a
        add a,a
        sub e
        add a,h
        ld c,a
        ld b,0
        ld a,l
        sub h
        inc a
        ld hl,OWNER
        add hl,bc
        ld b,a
        ld a,(V_OWN)
.col:   ld (hl),a
        inc hl
        djnz .col
        pop hl
        ld a,e
        cp d
        inc e
        jr c,.row
        ret

; ---- SITE_LOCAL_COPIER_BAND: JP h_copy (over LD H,.. / LD D,..) ------------------------------------------------------------
h_copy: HLIB_SPEED_IN V_LATCH
        push af
        push bc
        push de
        push hl
        call hlib_db_back
        ld (V_P),a
        xor a
        ld (V_N),a
        ld (V_TR),a
        ld hl,ATTRS
        ld (V_PTR),hl
        ld hl,OWNER
        ld (V_OWNP),hl
        call cut
.tr:    xor a
        ld (V_TC),a
.tc:    call tile
        ld hl,(V_OWNP)
        inc hl
        ld (V_OWNP),hl
        ld a,(V_TC)
        inc a
        ld (V_TC),a
        cp 15
        jr nz,.tc
        ld a,(V_TR)
        inc a
        ld (V_TR),a
        cp 6
        jr nz,.tr
        call clear
neg_cm: ld hl,ATTRS
        ld a,(V_N)
        call hlib_commit
        pop hl
        pop de
        pop bc
        pop af
        HLIB_SPEED_OUT V_LATCH
        ld h,high SITE_BUFFER_BASE
        ld d,high HW_SCREEN
        jp SITE_LOCAL_COPIER_BAND + 4

; One tile (V_TR, V_TC): if plane 0 has ink there, its pattern and attributes.
tile:   ld a,(V_TR)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,32
        ld (V_Y),a
        call rowaddr
        ld a,(V_TC)
        add a,a
        inc a
        add a,l
        ld l,a
        ld (V_PA),hl
        ld b,16
        ld c,0
.e:     ld a,c
        or (hl)
        inc l
        or (hl)
        dec l
        ld c,a
        call down
        djnz .e
        ld a,c
        or a
        ret z
        ld a,(V_N)
        cp NSPR
        jr c,.ok
        ld hl,V_OVER
        inc (hl)
        ret
.ok:    ld hl,V_P
        add a,(hl)
        ld e,a                  ; E = the pattern number
        srl a
        ld d,a
        ld a,e
        rrca
        and 0x80
        or d
        ld bc,0x303B            ; not-address: the sprite select port
        out (c),a
        ld hl,(V_PA)
        ld b,16
.p:     ld a,(hl)
        call conv
        inc l
        ld a,(hl)
        call conv
        dec l
        call down
        djnz .p
        ld hl,(V_PTR)
        ld a,(V_TC)
        add a,a
        add a,a
        add a,a
        add a,a
        add a,40                ; not-address: x = byte column x 8 + 32
        ld (hl),a
        inc hl
        ld a,0
        adc a,0
        ld c,a                  ; X8
        ld a,(V_Y)
        add a,32
        ld (hl),a
        inc hl
        push hl
        ld hl,(V_OWNP)
        ld a,(hl)
        or a
        jr nz,.t
        inc a
.t:     ld e,a
        ld d,0
        ld hl,typepal - 1
        add hl,de
        ld a,(hl)
        pop hl
        or c
        ld (hl),a
        inc hl
        ld a,(V_N)
        ld e,a
        ld a,(V_P)
        add a,e
        ld e,a
        srl a
        or 0xC0                 ; visible, 5-byte form
        ld (hl),a
        inc hl
        ld a,e
        and 1
        rrca
        rrca
        or 0x80                 ; 4-bit pattern, N6
        ld (hl),a
        inc hl
        ld (V_PTR),hl
        ld hl,V_N
        inc (hl)
        ret

; A = screen y (0-127) -> HL = its row in the plane (byte column 0). D lost.
rowaddr: ld d,a
        and 0x38
        rlca
        rlca
        ld l,a
        ld a,d
        and 0xC0
        rrca
        rrca
        rrca
        ld h,a
        ld a,d
        and 7
        or h
        or high PLANE
        ld h,a
        ret

; HL one pixel row down in screen layout. A lost.
down:   inc h
        ld a,h
        and 7
        ret nz
        ld a,l
        add a,0x20
        ld l,a
        ret c
        ld a,h
        sub 8
        ld h,a
        ret

; Rows y 32-127, bytes 0-31. cut: buffer AND plane 1, plane 1 = 0xFF; then plane 0 AND NOT buffer (the sprites show
; only what the cut buffer does not: scenery ink drawn over a fighter stays on the ULA). clear: plane 0 = 0, no owners.
cut:    nextreg 0x51,PAGE_B
        ld c,2
        call planes
        nextreg 0x51,PAGE_A
        ld c,1
        jp planes
clear:  ld c,0
        call planes
        ld hl,OWNER
        ld b,NOWNER
        xor a
.o:     ld (hl),a
        inc hl
        djnz .o
        ld (V_FIGS),a
        ret
planes: ld hl,PLANE + 0x80
        ld b,8
.a:     push bc
        ld b,0x80
        call run
        pop bc
        inc h
        ld l,0x80
        djnz .a
        ld l,0
        ld b,8
.b:     push bc
        ld b,0
        call run
        pop bc
        inc h
        djnz .b
        ret
; B bytes from HL (B = 0: 256), C = the mode: 2 cut, 1 plane AND NOT buffer, 0 plane = 0.
run:    ld a,h
        add a,BUF_PLANE
        ld d,a                  ; D:E = the buffer byte
run_l:  ld e,l
        ld a,c
        or a
        jr z,run_z
        dec a
        jr z,run_m
        ld a,(de)
neg_and: and (hl)
        ld (de),a
        ld (hl),0xFF
        jr run_n
run_m:  ld a,(de)
        cpl
        and (hl)
        ld (hl),a
        jr run_n
run_z:  ld (hl),0
run_n:  inc l
        djnz run_l
        ret

; A = a byte of plane 0 (leftmost pixel = bit 7): its 4 pattern bytes to the pattern port. A lost.
conv:   push hl
        push af
        rrca
        rrca
        rrca
        rrca
        and 0x0F
        add a,a
        ld l,a
        ld h,high NIBTAB
        ld a,(hl)
        out (0x5B),a            ; not-address: the sprite pattern port
        inc l
        ld a,(hl)
        out (0x5B),a            ; not-address: the sprite pattern port
        pop af
        and 0x0F
        add a,a
        ld l,a
        ld a,(hl)
        out (0x5B),a            ; not-address: the sprite pattern port
        inc l
        ld a,(hl)
        out (0x5B),a            ; not-address: the sprite pattern port
        pop hl
        ret

; ---- SITE_LOCAL_FIGURE_PLAYER: JP h_player (over LD HL,nn) -------------------------------------------------------------------
h_player:
        push af
        ld a,1
        ld (V_TYPE),a
        pop af
        ld hl,SITE_LOCAL_PLAYER_GFX
        jp SITE_LOCAL_FIGURE_PLAYER + 3

; ---- SITE_LOCAL_WINDOW_DRAW: JP h_window (over LD HL,nn): every sprite hidden ----------------------------------------------
h_window:
        HLIB_SPEED_IN V_LATCH
        push af
        push bc
        push de
        push hl
        ld hl,ATTRS
        xor a
        call hlib_commit
        pop hl
        pop de
        pop bc
        pop af
        HLIB_SPEED_OUT V_LATCH
        ld hl,HW_SCREEN + 0x21  ; not-address: the window's first screen byte, as the original's operand
        jp SITE_LOCAL_WINDOW_DRAW + 3

        INCLUDE "lib/hlib_commit.asm"
        INCLUDE "lib/hlib_pace.asm"

; palette offset << 4 of the figure types: the player, the opponent
typepal: db 0x10, 0x20
code_end:
        ASSERT code_end <= NIBTAB

        ORG NIBTAB
; nibble (leftmost pixel = bit 3) -> two pattern bytes (leftmost pixel = high nibble of a byte)
nibtab: db 0x00,0x00, 0x00,0x01, 0x00,0x10, 0x00,0x11
        db 0x01,0x00, 0x01,0x01, 0x01,0x10, 0x01,0x11
        db 0x10,0x00, 0x10,0x01, 0x10,0x10, 0x10,0x11
        db 0x11,0x00, 0x11,0x01, 0x11,0x10, 0x11,0x11
page_end:

; ---- start-up, called once by the stub -------------------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's own setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment off
        ld hl,colours           ; bank n, index 1 = the colour of figure type n
        ld d,1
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
        cp 3
        jr nz,.c
        nextreg 0x4B,0          ; sprite transparency index
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x15,0x01       ; sprites visible (SLU order)
        ret
colours: db 0x03, 0xE0          ; RGB332: blue (the player), red (the opponent); provisional
setup_end:

        SAVEBIN "wott_page.bin",0x3000,page_end-0x3000
        SAVEBIN "wott_setup.bin",0xD000,setup_end-0xD000   ; not-address: the loader stub's setup origin

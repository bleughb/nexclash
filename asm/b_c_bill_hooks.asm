; B.C. Bill (48K) - every XOR figure a solid, masked hardware sprite over the game's own pixels
; (patch.xor-overlay-keep-ula), the figure colours the painter sets kept in a hidden attribute copy that the walking
; random read sees (patch.virtual-read); the painter and the screen decoder run whole at 28 MHz in pace windows
; (patch.pace-limiter). Facts: games/b_c_bill.md; sites: docs/sites/b_c_bill.json.
;
; Hidden copy: Next page SHPAGE, mapped at MMU slot 0 only while a hook runs, the cell of attribute address A at
; A - 0x4000 (RES 6,H). It holds the original's attribute file at every moment: the painter's cell store (e_paint)
; goes there only, the other attribute writers (the decoder's stores, e_fill) store to the ULA as the game and
; mirror into it. The random routine's read (e_vread) returns the hidden cell for an attribute address and
; hlib_vread's answer elsewhere (the original byte of every patched byte, the alt-ROM hook area included).
; Figures: the interrupt handler's queue calls the dispatcher once per XOR plot, so a plot is a toggle of the key
; (plotter entry, graphic, x, y): e_fig shows a new key on 2 or 6 sprites (16 x 16, 4-bit) or hides the key's
; sprites when the same plot comes again (the erase), then runs the dispatcher as the game. A figure's sprites are
; opaque inside its outline: ink pixels in the ink, and in each graphic row the paper pixels between its first and
; last ink pixel in the paper (both from the colour most cells under the figure hold); only pixels outside that mask
; are transparent, so nothing under a figure (the ULA's XOR pixels, a figure behind) shows through it. Depth: the
; figure whose bottom is lower on the screen is in front (higher sprite ids; every toggle rebuilds the sprite list
; from the depth list ORD through the attribute port).
; Speed (patch.pace-limiter, game-routine windows): the attribute painter (attr.writer) and the screen decoder
; (local.screen.draw, local.rle.attrs) each run whole at 28 MHz with interrupts off inside one pace window; the
; game's speed is given back at the end and the window waits out the original routine's 3.5 MHz time (the painter:
; its exact T from its arguments; the decoder: its 28 MHz time x K_DEC). The game's interrupt handler never runs at
; 28 MHz: inside a window the hooks poll the video line, and a few lines before the frame interrupt (the line the
; handler last started at, learned by isr_in) they give the game's speed back, open interrupts and HALT until the
; handler has run. The handler's time is left out of every window (isr_in holds, int_take resumes after it); the
; figure hook's time and the windows' 3.5 MHz entries go to the debt, which the windows' waits repay.
; Hooks in alt ROM image 1 (no RAM of their own but HLIB_V_VREAD, covered by the virtual read's table); the window
; and figure code, the pace library and its state in SHPAGE, run while a hook has the page at slot 0.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "lib/hlib_speed.asm"

SHPAGE  EQU 25                  ; not-address: Next page of the hidden copy + window and figure code (bank 12's upper half)
MMU0    EQU 0x50                ; not-address: NextReg of MMU slot 0, where a hook maps SHPAGE
ROMPG   EQU 0xFF                ; not-address: MMU value that shows the ROM again
NBIG    EQU 6                   ; not-address: big figure slots, 6 sprites each
NSMALL  EQU 26                  ; not-address: small figure slots, 2 sprites each
NSLOT   EQU NBIG+NSMALL         ; not-address: figure slots (the recording's peak is 24 open, 3 of them big, 41 sprites)
SPS     EQU 6                   ; not-address: sprites a big slot
NSPR    EQU NBIG*SPS+NSMALL*2   ; not-address: figure sprites (ids 1-88, 4-bit patterns 0-87)
NENT    EQU 8                   ; not-address: known plotter entries
PATP    EQU 0x5B                ; not-address: the sprite pattern upload port
SPRA    EQU 0x57                ; not-address: the sprite attribute upload port
L_NEAR  EQU 4                   ; not-address: lines of the band before the interrupt in which a window hands it over
K_DEC   EQU 100                 ; not-address: the decoder's original time per unit of its 28 MHz window time, x 16
W_FIX   EQU 8                   ; not-address: a window's 3.5 MHz entry and exit, 1/16 lines (debt)
FIG_FIX EQU 8                   ; not-address: the figure hook's 3.5 MHz entry and exit, 1/16 lines (debt)
HLIB_PACE_NL EQU 312            ; not-address: 48K timing, lines a frame
; ---- SHPAGE layout (offsets, the page at slot 0) ----
HLIB_V_PACE EQU 0x0000          ; not-address: SHPAGE: the pace library's 26 bytes, zero at start
V_GSPD  EQU 0x001A              ; not-address: SHPAGE: the game's speed at the open window's entry
V_IFF   EQU 0x001B              ; not-address: SHPAGE: 1 = the window's caller had interrupts on
V_HELD  EQU 0x001C              ; not-address: SHPAGE: 1 = isr_in held the window's time (int_take's HALT)
V_TGT   EQU 0x001D              ; not-address: SHPAGE: the painter window's target (2 bytes, 1/16 lines)
V_CNT   EQU 0x001F              ; not-address: SHPAGE: decoder stores until the next window tick
V_MODE  EQU 0x0020              ; not-address: SHPAGE: 0 the painter's window, 1 the decoder's
ORDN    EQU 0x0021              ; not-address: SHPAGE: figure slots in the depth list
V_HIGH  EQU 0x0022              ; not-address: SHPAGE: the id above the highest figure sprite id written
V_NEED  EQU 0x0023              ; not-address: SHPAGE: sprites the new figure needs (columns x blocks)
V_NK    EQU 0x0024              ; not-address: SHPAGE: the new figure's depth key
V_BEST  EQU 0x0025              ; not-address: SHPAGE: the figure's colour cell (majority)
V_BCNT  EQU 0x0026              ; not-address: SHPAGE: its count
V_R0    EQU 0x0027              ; not-address: SHPAGE: box: first cell row
V_R1    EQU 0x0028              ; not-address: SHPAGE: box: last cell row
V_C0    EQU 0x0029              ; not-address: SHPAGE: box: first cell column
V_C1    EQU 0x002A              ; not-address: SHPAGE: box: last cell column
V_CW    EQU 0x002B              ; not-address: SHPAGE: cells a row of the figure's box
V_FL    EQU 0x002C              ; not-address: SHPAGE: the figure hook's line at its open (2 bytes)
V_FP    EQU 0x002E              ; not-address: SHPAGE: the colour count's first hidden cell (2 bytes)
V_PB    EQU 0x0030              ; not-address: SHPAGE: the new figure's first pattern (its pool entry's)
V_CL    EQU 0x0031              ; not-address: SHPAGE: the pool class's first entry
V_CN    EQU 0x0032              ; not-address: SHPAGE: the pool class's entries
V_PLO   EQU 0x0034              ; not-address: SHPAGE: first line of the hand-over band (2 bytes)
V_LRN   EQU 0x0036              ; not-address: SHPAGE: 1 = V_PLO learned from a handler start
V_PCNT  EQU 0x0037              ; not-address: SHPAGE: painter cells until the next poll
KEY     EQU 0x0100              ; not-address: scratch key (ent 2, graphic 2, y, x) in SHPAGE
V_S     EQU 0x0106              ; not-address: scratch: slot
V_W     EQU 0x0107              ; not-address: scratch: bytes a graphic row (2, 3 or 4)
V_R     EQU 0x0108              ; not-address: scratch: rows
V_PAL   EQU 0x0109              ; not-address: scratch: palette offset * 16
V_K     EQU 0x010A              ; not-address: scratch: sprite of the slot
V_Y     EQU 0x010B              ; not-address: scratch: sprite y
V_C     EQU 0x010C              ; not-address: scratch: sprite columns of the figure (1 or 2)
V_N     EQU 0x010D              ; not-address: scratch: sprites of the slot (2 or 6)
V_COL   EQU 0x010E              ; not-address: scratch: column of sprite V_K (0 or 1)
V_BR    EQU 0x010F              ; not-address: scratch: block row of sprite V_K (16 lines each)
V_RN    EQU 0x0110              ; not-address: scratch: the colour count's rows left
V_WT    EQU 0x0112              ; not-address: SHPAGE: the window's target at its wait (2 bytes, 1/16 lines)
V_I     EQU 0x0114              ; not-address: scratch: the new slot's place in the depth list
ORD     EQU 0x0140              ; not-address: SHPAGE: the depth list (slots, back first)
ORDX    EQU ORD+0x80            ; not-address: SHPAGE: per list place its slot's key x (the toggle's CPIR)
ORDD    EQU ORD+0xA0            ; not-address: SHPAGE: per list place its slot's depth key
SIDT    EQU 0x0160              ; not-address: SHPAGE: per slot the first sprite id it is shown on (32)
FT      EQU 0x0200              ; not-address: SHPAGE: the figure table, 8 bytes a slot (byte 7 = depth key)
P4TAB   EQU 0x1000              ; not-address: SHPAGE: 4 pattern bytes for each graphic byte, ink nibble 1 (1 KB)
LFILL   EQU 0x1400              ; not-address: SHPAGE: a byte's bits from its first (left) ink pixel to the right edge
RFILL   EQU 0x1500              ; not-address: SHPAGE: a byte's bits from the left edge to its last ink pixel
SPOOL   EQU 0x0180              ; not-address: SHPAGE: per slot its pool entry (32)
SPAL    EQU 0x01A0              ; not-address: SHPAGE: per slot its palette offset (32)
NPB     EQU 6                   ; not-address: pool entries of 6 patterns (figures of 3 to 6 sprites): patterns 0-35
NPS     EQU 42                  ; not-address: pool entries of 2 patterns: patterns 36-119 (120-127 unused)
NPOOL   EQU NPB+NPS             ; not-address: pool entries (at least the slots of each class: always one free)
PREF    EQU 0x1F00              ; not-address: SHPAGE: per pool entry the slots showing it (NPOOL, 48 at most)
PALK    EQU 0x1F30              ; not-address: SHPAGE: per palette offset its colour + 0x80 (0 none) (16)
PALR    EQU 0x1F40              ; not-address: SHPAGE: per palette offset the slots using it (16)
PRR     EQU 0x1F50              ; not-address: SHPAGE: the pool classes' next-victim offsets (big, small)
PKL     EQU 0x1F60              ; not-address: SHPAGE: per pool entry its graphic's low byte (NPOOL, CPIR)
PKH     EQU 0x1F90              ; not-address: SHPAGE: its graphic's high byte (NPOOL)
PKE     EQU 0x1FC0              ; not-address: SHPAGE: its plotter entry's low byte (0 empty) (NPOOL)
MBUF    EQU 0x1700              ; not-address: SHPAGE: the shown figure's mask bytes, 4 a row (48 rows at most)
CNT     EQU 0x1680              ; not-address: SHPAGE: colour counts (128)
SATTR   EQU 0x1B00              ; not-address: SHPAGE: per slot its sprites' 5 attribute bytes (32 a slot)
ATTRH   EQU HW_ATTR>>8          ; the attribute file's high byte
HLIB_V_VREAD   EQU SITE_LOCAL_HOOK_VREAD_RAM
HLIB_VREAD_TAB EQU vtab
VHI     EQU 0xE000              ; not-address: no patched byte at or above this (the game's stack is up there)
VTAB_SIZE EQU 230               ; not-address: room for the virtual read's table and original bytes (filled by the engine)

        ORG 0x386E              ; not-address: the 48K ROM's free block
; ---- local.paint.cell: EX AF,AF' / LD A,(HL) / AND 248 (/ LD (HL),A / EX AF,AF' / OR (HL) / LD (HL),A) -> JP e_paint
; Reached only inside the painter's window (w_paint: 28 MHz, interrupts off, SHPAGE at slot 0). The original's
; read-modify-write on the hidden cell (A, F, A', F' as the game); the ULA cell is not written. Then the poll.
e_paint: res 6,h                ; the hidden cell
        ex af,af'
        ld a,(hl)
        and 0xF8                ; not-address: AND 248 as the game
neg_paint:
        ld (hl),a
        ex af,af'
        or (hl)
        ld (hl),a
        set 6,h
        push af                 ; the video line read when the poll's count of cells runs out
        ld a,(V_PCNT)
        dec a
        ld (V_PCNT),a
        call z,poll
        pop af
        jp SITE_LOCAL_PAINT_CELL+8

; ---- attr.writer: PUSH AF / PUSH BC / PUSH DE -> JP w_paint: the whole painter at 28 MHz in one pace window, padded
; to its original time (from its arguments: p_open). Its pushes, cells and RET run as the game's.
w_paint: push af
        push bc
        push de
        push hl
        call w_open             ; interrupts off, 28 MHz, SHPAGE at slot 0; the game's speed and IFF kept
        pop hl
        pop de
        push de
        push hl
        call p_open             ; the window, its target from D / E / H / L
        pop hl
        pop de
        pop bc
        pop af
        call pp_body            ; the game's painter, its cell stores through e_paint
        push af
        push bc
        push de
        push hl
        jp w_end
pp_body: push af                ; the displaced PUSH AF / PUSH BC / PUSH DE
        push bc
        push de
        jp SITE_ATTR_WRITER+3

; ---- local.screen.draw: LD A,255 / LD (full-screen flag),A -> JP e_cls: the decoder redraws the whole screen over the
; figures, so every figure slot is freed and its sprites hidden; then the whole decoder in a window (x K_DEC).
e_cls:  push af
        push bc
        push de
        push hl
        call w_open
        call d_open
        call p_clear            ; every figure slot freed, every figure sprite hidden
        pop hl
        pop de
        pop bc
        pop af
        call cls_body
        push af
        push bc
        push de
        push hl
        jp w_end
cls_body: ld a,0xFF             ; not-address: the displaced LD A,255
        ld (SITE_LOCAL_RLE_WRAP+10),a   ; the decoder's whole-screen flag (0xCA13), as the game
        jp SITE_LOCAL_SCREEN_DRAW+5

; ---- local.rle.attrs: XOR A / LD (full-screen flag),A -> JP w_rleat: the decoder's colour-only draw in a window.
w_rleat: push af
        push bc
        push de
        push hl
        call w_open
        call d_open
        pop hl
        pop de
        pop bc
        pop af
        call at_body
        push af
        push bc
        push de
        push hl
        jp w_end
at_body: xor a                  ; the displaced XOR A / LD (flag),A
        ld (SITE_LOCAL_RLE_WRAP+10),a
        jp SITE_LOCAL_RLE_ATTRS+4

; w_open: a window's entry (the caller saved its registers): interrupts off FIRST (the game's handler never at
; 28 MHz), then 28 MHz and SHPAGE at slot 0; V_GSPD = the game's speed, V_IFF = its interrupts. AF, BC, DE lost.
w_open: HLIB_IFF_DI
        ld e,0
        jp po,$+5               ; JP 3 bytes + LD E,1 2 bytes
        ld e,1                  ; E = the caller's IFF
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,7                  ; not-address: NextReg 7, the speed
        out (c),a
        inc b
        in a,(c)
        and 3
        ld d,a                  ; D = the game's speed
neg_speed:
        nextreg 0x07,3
        nextreg MMU0,SHPAGE
        ld a,d
        ld (V_GSPD),a
        ld a,e
        ld (V_IFF),a
        ret

; w_end: the window's exit (stack: AF BC DE HL as the routine left them, then the caller's return): w_endp's wait at
; the game's speed, then w_fin.
w_end:  jp w_endp
w_fin:  nextreg MMU0,ROMPG       ; A = 1: the caller had interrupts on (opened after the ROM is back)
        or a
        jr z,wf_d
        ei
wf_d:   pop hl
        pop de
        pop bc
        pop af
        ret

; int_take: inside a window, the frame interrupt a few lines away: the game's speed, the ROM at slot 0, interrupts on
; and HALT: the handler runs at the game's clock (its time held out of the window: isr_in, then the resume); then 28 MHz
; and SHPAGE again. In the decoder's window (x K) the lines asleep go to the debt instead of the window. AF, BC lost.
int_take: push de
        push hl
        ld a,(V_MODE)
        or a
        call nz,hlib_pace_tick  ; the decoder's window counted up to here
        xor a
        ld (V_HELD),a
        ld a,(V_GSPD)
        nextreg 0x07,a
        nextreg MMU0,ROMPG
        ei
        halt
it_ret: di                      ; isr_in knows this return address: the hold only for a handler started here
        nextreg 0x07,3
        nextreg MMU0,SHPAGE
        ld a,(V_HELD)
        or a
        jr z,it_im1
        call hlib_pace_resume   ; the handler's time left out (it has ended: back from its RETI)
        jr it_m
it_im1: ld a,(V_LRN)            ; no hold: an IM 1 handler (the ROM's, about a line): the band from the line now
        or a
        jr nz,it_m
        call hlib_line
        ld de,3+2+L_NEAR        ; not-address: the ROM handler's line, then the band's 2 + L_NEAR before the start
        or a
        sbc hl,de
        jr nc,it_p
        ld de,HLIB_PACE_NL
        add hl,de
it_p:   ld (V_PLO),hl
        ld a,1
        ld (V_LRN),a
it_m:   ld a,(V_MODE)
        or a
        jr z,it_x
        call hlib_since         ; HL = lines asleep (the handler held out); the window goes on from now
        call hlib_pace_wait.x16
        call hlib_debt_add
it_x:   pop hl
        pop de
        ret

; im1_t: an IM 1 interrupt while a window waits with SHPAGE at slot 0 (SHPAGE 0x0038 jumps here): the ROM's handler
; with the ROM at slot 0, then SHPAGE again.
im1_t:  nextreg MMU0,ROMPG
        call 0x0038             ; not-address: the ROM's IM 1 handler
        nextreg MMU0,SHPAGE
        ret

; ---- local.isr: DI / PUSH AF / PUSH HL -> JP isr_in: when the handler started in a window's hand-over (int_take's
; HALT: its return address is it_ret), the pace hold starts (int_take resumes it after the handler's RETI) and the
; line the handler started at gives the hand-over band (isr_hold). Any other start: the game's code at once.
isr_in: di
        push af
        push hl
        ld hl,4                 ; not-address: the return address above the two pushes
        add hl,sp
        ld a,(hl)
        cp it_ret&0xFF
        jr nz,ii_go
        inc hl
        ld a,(hl)
        cp it_ret>>8
        jr z,ii_h
ii_go:  pop hl                  ; A, F, HL as the game had them
        pop af
        push af
        push hl
        jp SITE_LOCAL_ISR+3
ii_h:   pop hl
        pop af
        push af
        push hl
        push bc
        push de
        nextreg MMU0,SHPAGE
        call isr_hold
        nextreg MMU0,ROMPG
        pop de
        pop bc
        jp SITE_LOCAL_ISR+3

; ---- local.rand.read: LD A,(HL) / POP HL / POP DE (/ RET) -> JP e_vread. A = the original's byte at HL, F kept.
; The walker also reads the stack below SP (stale bytes): the live byte is read before the hook pushes anything,
; and an address at or above VHI (no patched byte there; the engine checks it) returns that byte as it was.
; Interrupts off before the speed switch, the caller's speed back before they open again (the game's handler never
; starts at 28 MHz).
e_vread: ld a,(hl)              ; the live byte, before any push
        push af                 ; A = the live byte, F = the caller's
        push bc
        HLIB_IFF_DI
        ld c,0
        jp po,$+5               ; JP 3 bytes + LD C,1 2 bytes
        ld c,1                  ; C bit 0 = the caller's IFF
        push bc                 ; [af] [bc] [iff]
        HLIB_SPEED_IN_SP        ; [af] [bc] [iff] [speed]
neg_vread:
        ld a,h
        cp VHI>>8
        jr nc,ev_live
        sub ATTRH
        cp 3                    ; not-address: three pages of attribute cells
        jr nc,ev_lib
        nextreg MMU0,SHPAGE
neg_attr:
        res 6,h
        ld b,(hl)               ; the hidden cell
        set 6,h
        nextreg MMU0,ROMPG
        jr ev_put
ev_lib: call hlib_vread         ; F kept
        ld b,a
ev_put: HLIB_SPEED_OUT_SP       ; B = the answer
        ld a,b
        pop bc                  ; C = the caller's IFF
        bit 0,c
        jr z,ev_p1
        ei
ev_p1:  pop bc
        ex (sp),hl              ; L = the caller's F
        ld h,a
        ex (sp),hl
        pop af                  ; A = the answer, F = the caller's
        jr ev_end
ev_live: HLIB_SPEED_OUT_SP
        pop bc                  ; C = the caller's IFF
        bit 0,c
        jr z,ev_l1
        ei
ev_l1:  pop bc
        pop af                  ; the live byte, the caller's F
ev_end: pop hl
        pop de
        jp SITE_LOCAL_RAND_READ+3

; ---- local.rle.store_a / _b: LD (DE),A / INC DE / CALL wrap -> JP e_rle_a / e_rle_b. Reached only inside a decoder
; window (28 MHz, interrupts off, SHPAGE at slot 0): the store as the game, an attribute cell mirrored into the hidden
; copy, a window tick every 256 stores, the poll.
e_rle_a: ld (de),a
        call st_mirror
        inc de
        push hl
        ld hl,SITE_LOCAL_RLE_STORE_A+5   ; the game's own return address: the wrap may pop it (POP AF) at the end
        ex (sp),hl
        jp SITE_LOCAL_RLE_WRAP
e_rle_b: ld (de),a
        call st_mirror
        inc de
        push hl
        ld hl,SITE_LOCAL_RLE_STORE_B+5   ; the game's own return address: the wrap may pop it (POP AF) at the end
        ex (sp),hl
        jp SITE_LOCAL_RLE_WRAP
st_mirror: push af
        ld a,d
        sub ATTRH
        cp 3                    ; not-address: three pages of attribute cells
        jr nc,sm_t
        pop af
        push af
        ex de,hl
        res 6,h
neg_mirror:
        ld (hl),a
        set 6,h
        ex de,hl
sm_t:   ld a,(V_PCNT)
        dec a
        ld (V_PCNT),a
        call z,d_poll
        pop af
        ret

; ---- local.fill.loop: LD (HL),A / INC HL / DJNZ (/ RET) -> JP e_fill: the whole loop, each cell mirrored
e_fill: ld (hl),a
        call mirror_hl
        inc hl
        djnz e_fill
        jp SITE_LOCAL_FILL_LOOP+4

; mirror_hl: the byte just stored at HL goes to the hidden copy too when HL is an attribute cell. All kept.
mirror_hl: push de
        ld d,h
        ld e,l
        push af
        ld a,d
        sub ATTRH
        cp 3                    ; not-address: three pages of attribute cells
        jr nc,mh_x
        pop af
        call mirror_at
        pop de
        ret
mh_x:   pop af
        pop de
        ret
; mirror_at: DE = an attribute cell just stored -> the same byte in the hidden copy, at 28 MHz (interrupts off
; before the switch, the speed given back before they open). All kept.
mirror_at: push af
        push bc
        HLIB_IFF_DI
        ld b,0
        jp po,$+5               ; JP 3 bytes + LD B,1 2 bytes
        ld b,1                  ; B bit 0 = the caller's IFF
        push bc                 ; [af] [bc] [iff]
        HLIB_SPEED_IN_SP        ; [af] [bc] [iff] [speed]
        push hl
        ld h,d
        ld l,e
        ld c,(hl)
        nextreg MMU0,SHPAGE
        res 6,h
        ld (hl),c
        nextreg MMU0,ROMPG
        pop hl
        HLIB_SPEED_OUT_SP
        pop bc
        bit 0,b
        jr z,ma_x
        ei
ma_x:   pop bc
        pop af
        ret

; ---- local.fig.call: CALL plotter.entry -> CALL e_fig (in the interrupt handler, interrupts off).
; A = frame, DE = descriptor, H = x, L = y: toggle the key's sprites, then the dispatcher as the game. Its time goes
; to the pace debt (the windows' waits repay it).
e_fig:  push af
        push bc
        HLIB_SPEED_IN_SP        ; 28 MHz from here to the exit (DE, HL saved after the switch)
        push de
        push hl
        nextreg MMU0,SHPAGE
        call f_open
        ld (KEY+4),hl           ; y, x
        ld hl,9                 ; not-address: the saved A under HL, DE, the speed word, BC and F
        add hl,sp
        ld a,(hl)
        and 7                   ; not-address: the frame as the dispatcher takes it
        ex de,hl                ; HL = descriptor
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (KEY),de             ; the plotter entry
        add a,a
        ld c,a
        ld b,0
        add hl,bc
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (KEY+2),hl           ; the graphic
        call toggle
        call f_close
        nextreg MMU0,ROMPG
        pop hl
        pop de
        HLIB_SPEED_OUT_SP
        pop bc
        pop af
        jp SITE_PLOTTER_ENTRY

        INCLUDE "lib/hlib_vread.asm"

vtab:   ds VTAB_SIZE,0xFF
rom_end:

; ---- SHPAGE, run at slot 0 while a hook has it mapped: state, the window code, the pace library, the figures ----
        ORG 0x0000              ; not-address: SHPAGE offset 0
pcode:
        ds 0x38,0               ; not-address: the pace state and window variables (zero at start)
        jp im1_t                ; an IM 1 interrupt while a window waits with SHPAGE at slot 0

; ---- figure helpers in the room before the scratch area (0x003B-0x00FF) ----
; tf_pick: HL = first slot's table entry, C = its number, B = slots -> Z and HL / C at the first free slot; NZ when
; none is free. AF, DE lost.
tf_pick: ld de,8                ; not-address: bytes a slot
tp_l:   ld a,(hl)
        or a
        ret z
        add hl,de
        inc c                   ; NZ (C stays under 32)
        djnz tp_l
        ret

; er_slot: A = slot: its sprites hidden where they are shown (5 bytes each through the attribute port; the gap stays
; until a placement needs it), then the slot out of the depth list. AF, BC, DE, HL lost.
er_slot: push af
        call sprbase            ; B = its sprites
        pop af
        push af
        ld e,a
        ld d,SIDT>>8
        ld a,e
        add a,SIDT&0xFF
        ld e,a
        ld a,(de)               ; its first id
        push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop bc
        ld c,SPRA
er_h:   xor a
        out (c),a
        out (c),a
        out (c),a
        ld a,0x40               ; not-address: invisible, fifth byte on
        out (c),a
        xor a
        out (c),a
        djnz er_h
        pop af
        jp ord_del

; ordslot: A = list index -> A = ORD[A]. HL lost.
ordslot: ld hl,ORD
        add a,l
        ld l,a
        ld a,(hl)
        ret

; sidp: A = slot -> HL = its SIDT entry. A lost.
sidp:   ld hl,SIDT
        add a,l
        ld l,a
        ret

; slot_end: A = slot -> A = its first id + its sprites (the id after it). B, HL lost.
slot_end: push af
        call sprbase
        pop af
        call sidp
        ld a,(hl)
        add a,b
        ret

; wslot: E = slot, D = its first id, B = its sprites: its SATTR bytes (5 a sprite) out through the attribute port
; from id D. BC, DE kept; AF, HL lost.
wslot:  push bc
        push de
        ld a,d
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop de
        pop bc
        push bc
        push de
        ld a,b
        add a,a
        add a,a
        add a,b
        ld b,a                  ; B = 5 bytes a sprite
        ld l,e
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h
        add a,SATTR>>8
        ld h,a                  ; HL = SATTR + 32 slot
        ld c,SPRA
        otir
        pop de
        pop bc
        ret

        ds 0x0100-$,0           ; not-address: the helpers end before the scratch key (assembly fails past it)
        ds 0x0300-$,0           ; not-address: scratch, the depth list, the figure table (all zero at start)

; f_open / f_close: the figure hook's time to the pace debt. It runs in the game's interrupt handler (interrupts off,
; no hold or resume can come between), so one line reading at each end: debt += 16 x lines + FIG_FIX (its 3.5 MHz
; entry and exit). f_open: DE, HL kept; AF, BC lost. f_close: AF, BC, DE, HL lost.
f_open: push hl
        call hlib_line          ; DE kept
        ld (V_FL),hl
        pop hl
        ret
f_close: call hlib_line
        ld de,(V_FL)
        or a
        sbc hl,de
        jr nc,fcl_p
        ld de,HLIB_PACE_NL
        add hl,de
fcl_p:  add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl               ; sixteenths (under a frame: no overflow)
        ld de,FIG_FIX
        add hl,de
        jp hlib_debt_add

; isr_hold: the hold starts; V_PLO = the line the handler started at - 2 - L_NEAR (the band: V_PLO .. V_PLO + L_NEAR).
; AF, BC, DE, HL lost.
isr_hold: call hlib_pace_hold
        ld a,1
        ld (V_HELD),a
        ld (V_LRN),a
        ld hl,(HLIB_V_PACE+16)
        ld de,2+L_NEAR          ; not-address: lines before the handler's start
        or a
        sbc hl,de
        jr nc,ih_p
        ld de,HLIB_PACE_NL
        add hl,de
ih_p:   ld (V_PLO),hl
        ret

; poll: inside a window (interrupts off, 28 MHz, SHPAGE at slot 0): when the caller had interrupts on and the line is
; in the band before the frame interrupt, hand it to the game (int_take). Otherwise V_PCNT = the stores (cells) that
; may run before the next poll: 6 a line to the band's start (a cell or store costs well under 298 T at 28 MHz, a
; sixth of a line), 255 at most; 255 when the caller had interrupts off. Keeps every register and flag.
poll:   push af
        ld a,(V_IFF)
        or a
        jr z,pl_off
        push bc
        push hl
        push de
        ld a,(V_LRN)
        or a
        jr z,pl_t               ; the band not learned yet: wait for the handler once (it learns it)
        call hlib_line          ; HL = the line
        ld de,(V_PLO)
        or a
        sbc hl,de
        jr nc,pl_p
        ld de,HLIB_PACE_NL
        add hl,de
pl_p:   ld de,L_NEAR+1          ; not-address: lines of the band
        or a
        sbc hl,de
        jr c,pl_t               ; in the band: hand over
        ex de,hl
        ld hl,HLIB_PACE_NL-L_NEAR-1
        or a
        sbc hl,de               ; HL = lines to the band's start (1 or more)
        ld a,h
        or a
        jr nz,pl_mx
        ld a,l
        cp 42                   ; not-address: 6 x 42 = 252, the most the count holds
        jr nc,pl_mx
        add a,a
        ld l,a
        add a,a
        add a,l                 ; 6 a line
        jr pl_c
pl_mx:  ld a,255                ; not-address: the most the count holds
pl_c:   ld (V_PCNT),a
        pop de
        pop hl
        pop bc
        pop af
        ret
pl_t:   call int_take
        ld a,1                  ; not-address: the next cell polls again
        ld (V_PCNT),a
        pop de
        pop hl
        pop bc
        pop af
        ret
pl_off: ld a,255                ; not-address: interrupts off at the caller: no hand-over
        ld (V_PCNT),a
        pop af
        ret

; w_endp: the window's debt for its 3.5 MHz entry and exit, then the wait at 28 MHz with interrupts off (wpad: the
; painter's target, the decoder's 28 MHz time x K_DEC; the hand-over polls go on), the game's speed, then w_fin (the
; ROM at slot 0, interrupts as the caller had them, the registers, RET).
w_endp: ld hl,W_FIX
        call hlib_debt_add
        ld a,(V_MODE)
        or a
        jr nz,we_k
        ld hl,(V_TGT)
        jr we_w
we_k:   call hlib_pace_tick
        ld hl,(HLIB_V_PACE+2)
        ld a,K_DEC
        call hlib_mul8          ; HL = the window's lines x K: the original's time, sixteenths
we_w:
neg_pad:
        call wpad
        ld a,(V_GSPD)
        nextreg 0x07,a
        ld a,(V_IFF)
        jp w_fin

; wpad: HL = the window's target (1/16 lines from its open, at 3.5 MHz): wait until the window has lasted target -
; debt (polling: the hand-over goes on), then debt = debt - target + the window's time (at least 0, capped).
; AF, BC, DE, HL lost.
wpad:   ld (V_WT),hl
        push hl
        call hlib_pace_tick
        pop hl
        ld de,(HLIB_V_PACE+4)
        or a
        sbc hl,de               ; target - debt
        jr c,wp_end
        ld b,4                  ; not-address: sixteenths to lines
wp_q:   srl h
        rr l
        djnz wp_q
        ex de,hl                ; DE = lines to reach
wp_l:   ld hl,(HLIB_V_PACE+2)
        or a
        sbc hl,de
        jr nc,wp_end
        call poll
        push de
        call hlib_pace_tick
        pop de
        jr wp_l
wp_end: xor a
        ld (HLIB_V_PACE+10),a   ; the window closed
        ld hl,(HLIB_V_PACE+2)
        call hlib_pace_wait.x16 ; the window's time, sixteenths
        ld de,(HLIB_V_PACE+4)
        add hl,de               ; + debt
        jr c,wp_cap
        ld de,(V_WT)
        or a
        sbc hl,de               ; - target
        jr nc,wp_st
        ld hl,0
wp_st:  ld a,h
        cp 0xC0
        jr c,wp_w
wp_cap: ld hl,0xBFFF             ; not-address: the debt cap (as the pace library's)
wp_w:   ld (HLIB_V_PACE+4),hl
        ret

; p_open: the painter's window: open; V_TGT = the painter's original time from its arguments (D, E the box in pixels,
; H, L its place in pixels), 1/16 lines; the first poll. Its T: 466 + rows' clip (12, or 29 past row 24) + columns'
; clip (12 / 29 past column 32) + rows x (57 + 62 x columns); 287 when no row is left, 314 + the rows' clip's extra
; when no column is. AF, BC, DE, HL lost.
p_open: xor a
        ld (V_MODE),a
        push de
        push hl
        call hlib_pace_open
        pop hl
        pop de
        ld a,e
        rrca
        rrca
        rrca
        and 0x1F                ; not-address: pixel rows to cell rows
        inc a
        ld c,a                  ; C = rows
        ld a,d
        rrca
        rrca
        rrca
        and 0x1F                ; not-address: pixel columns to cell columns
        inc a
        ld b,a                  ; B = columns
        ld a,l
        rrca
        rrca
        rrca
        and 0x1F                ; not-address: the first cell row
        ld l,a
        ld a,h
        rrca
        rrca
        rrca
        and 0x1F                ; not-address: the first cell column
        ld h,a
        ld de,466               ; not-address: T, the fixed part
        ld a,l
        add a,c
        cp 24                   ; not-address: rows on the screen
        jr c,po_r
        ld a,24                 ; not-address: rows on the screen
        sub l
        jr z,po_e1
        ld c,a
        ld a,17                 ; not-address: the clip's extra T
        call po_add
po_r:   ld a,h
        add a,b
        cp 32                   ; not-address: columns on the screen
        jr c,po_c
        ld a,32                 ; not-address: columns on the screen
        sub h
        jr z,po_e2
        ld b,a
        ld a,17                 ; not-address: the clip's extra T
        call po_add
po_c:   ld a,24                 ; not-address: both clips' 12 T
        call po_add
        push de
        ld d,c
        ld e,b
        mul d,e                 ; DE = rows x columns
        ex de,hl
        add hl,hl
        ld d,h
        ld e,l                  ; DE = 2 x rows x columns
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl               ; HL = 64 x rows x columns
        or a
        sbc hl,de               ; 62 x rows x columns
        ld d,c
        ld e,57                 ; not-address: a row's T outside its cells
        mul d,e
        add hl,de               ; HL = rows x (57 + 62 x columns)
        pop de
        add hl,de
        jr po_t
po_e1:  ld hl,287               ; not-address: T with no row left
        jr po_t
po_e2:  ex de,hl
        ld de,152               ; not-address: 466 - 314: the fixed part becomes the early exit's
        or a
        sbc hl,de
po_t:   call div14
        ld (V_TGT),hl
        jp poll
po_add: add a,e
        ld e,a
        ret nc
        inc d
        ret

; div14: HL = HL / 14 (T to 1/16 lines: 224 T a line), as HL x 0x124A / 65536 (MUL: no loop). AF, BC, DE lost.
div14:  ld c,h                  ; C = the high byte
        ld d,l
        ld e,0x4A               ; not-address: the factor's low byte
        mul d,e
        ld a,d                  ; A = (low x 0x4A) / 256
        ld d,l
        ld e,0x12               ; not-address: the factor's high byte
        mul d,e
        ex de,hl                ; HL = low x 0x12
        add a,l
        ld l,a
        jr nc,$+3               ; JR 2 bytes + INC H 1 byte
        inc h
        ld d,c
        ld e,0x4A               ; not-address: the factor's low byte
        mul d,e
        add hl,de               ; the middle sum
        ld l,h
        ld h,0
        ld d,c
        ld e,0x12               ; not-address: the factor's high byte
        mul d,e
        add hl,de
        ret

; d_open: a decoder's window: open (x K_DEC at the wait), the first poll. AF, BC, DE, HL lost.
d_open: ld a,1
        ld (V_MODE),a
        xor a
        ld (V_CNT),a
        call hlib_pace_open
        jp poll

; d_poll: the decoder's window brought up to now and the poll (at most 255 stores apart: well under a frame). All kept.
d_poll: call d_tick
        jp poll
; d_tick: the decoder's window brought up to now. All kept.
d_tick: push af
        push bc
        push de
        push hl
        call hlib_pace_tick
        pop hl
        pop de
        pop bc
        pop af
        ret

; p_clear: every figure slot free, the depth list empty, every figure sprite hidden. AF, BC, HL lost.
p_clear: ld hl,FT
        ld b,0                  ; not-address: the figure table's 256 bytes (NSLOT * 8)
cl_l:   ld (hl),0
        inc hl
        djnz cl_l
        ld hl,PREF              ; no figure on any pool entry or palette offset (their keys and patterns stay)
        ld b,PALR+16-PREF       ; not-address: PREF, PALK and PALR
cl_r:   ld (hl),0
        inc hl
        djnz cl_r
        xor a
        ld (ORDN),a
        inc a                   ; the first figure sprite
        ld (V_HIGH),a
        ld b,127                ; not-address: every id a figure can be placed on
neg_cls:
cl_h:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz cl_h
        ret

        INCLUDE "lib/hlib_pace.asm"

; ---- the figure toggle and the sprites ----
; toggle: KEY shown in a listed slot -> its sprites hidden and the slot freed (the erase); else a known plotter's key
; -> a free slot (small first when the figure needs at most 2 sprites), its patterns from the pool (uploaded only on
; a miss), a palette offset for its ink and paper, its sprites placed in the depth order. AF, BC, DE, HL lost.
toggle: ld a,(ORDN)             ; the listed (used) slots only: their x bytes (ORDX) searched first
        or a
        jr z,tg_new
        ld c,a
        ld b,0
        ld hl,ORDX
tg_f:   ld a,(KEY+5)
        cpir
        jr nz,tg_new
        push bc
        push hl
        dec hl
        ld a,l
        sub ORDX-ORD
        ld l,a
        ld a,(hl)               ; the listed slot
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,FT>>8              ; HL = its figure table entry (FT 256-aligned, 8 bytes a slot)
        push hl
        inc l
        ld de,KEY
        ld b,6                  ; not-address: key bytes
tg_c:   ld a,(de)
        cp (hl)
        jr nz,tg_ne
        inc l
        inc e
        djnz tg_c
        pop hl
        pop de
        pop de
        ld (hl),0               ; the erase: the slot is free again
        ld a,l
        rrca
        rrca
        rrca
        and 0x1F                ; not-address: A = slot
        call unref              ; its pool entry and palette offset released (A kept)
neg_erase:
        call er_slot
        ret
tg_ne:  pop hl
        pop hl
        pop bc
        ld a,b
        or c
        jr nz,tg_f
tg_new: call entinfo            ; a new key: its size, or no sprite
        ret nc
        call fcolour            ; V_BEST: its colour cell
        ld a,(V_R)              ; sprites needed = columns * blocks of 16 rows
        add a,15                ; not-address: round up to a block
        rrca
        rrca
        rrca
        rrca
        and 0x0F                ; not-address: blocks
        ld b,a
        ld a,(V_C)
        cp 2                    ; not-address: two columns
        ld a,b
        jr nz,tg_1c
        add a,a
tg_1c:  ld (V_NEED),a
        cp 3                    ; not-address: more than a small slot holds
        jr nc,tf_big
        ld hl,FT+NBIG*8         ; a small figure: a small slot first
        ld bc,NSMALL*256+NBIG
neg_small:
        call tf_pick
        jr z,tf_got
tf_big: ld hl,FT
        ld bc,NBIG*256
        call tf_pick
        ret nz                  ; every slot in use: no sprite
tf_got: ld (hl),1
        inc hl
        ex de,hl
        ld hl,KEY
        ld a,c
        ld (V_S),a
        ld bc,6                 ; not-address: key bytes
        ldir
        ld a,(KEY+4)            ; the depth key: the figure's bottom line
        ld hl,V_R
        add a,(hl)
        jr nc,tf_k
        ld a,0xFF               ; not-address: the lowest place
tf_k:   ld (de),a               ; FT byte 7
        ld (V_NK),a
        call pool               ; V_PB: its patterns (uploaded on a miss)
        call palset             ; V_PAL: its palette offset
        call show
        ld a,(V_S)
        call ord_ins            ; A = its place in the depth list
        jp place

; unref: A = slot: its pool entry's and palette offset's counts down. A kept; F, E, HL lost.
unref:  push af
        add a,SPOOL&0xFF
        ld l,a
        ld h,SPOOL>>8
        ld e,(hl)               ; E = its pool entry
        add a,SPAL-SPOOL
        ld l,a
        ld a,(hl)               ; its palette offset
        add a,PALR&0xFF
        ld l,a
        ld h,PALR>>8
        dec (hl)
        ld a,e
        add a,PREF&0xFF
        ld l,a                  ; PREF and PALR share the high byte
        dec (hl)
        pop af
        ret

; pool: KEY's patterns -> V_PB (the pool entry's first pattern), SPOOL[V_S], the entry's count up. A hit: the entry
; of the figure's class that holds its graphic and plotter entry (shown by another figure or not). A miss: the next
; entry with no figure on it from the class's round-robin offset (PRR), the figure's patterns uploaded there (a
; pattern depends only on the graphic: ink nibble 1, mask nibble 2, colours from the palette offset). AF, BC, DE, HL
; lost.
pool:   ld a,(V_NEED)
        cp 3                    ; not-address: more than a small entry holds
        ld hl,PKL+NPB           ; the small class: entries NPB ..
        ld bc,NPS
        ld d,NPB
        jr c,po_s
        ld hl,PKL               ; the big class: entries 0 ..
        ld bc,NPB
        ld d,0
po_s:   ld a,d
        ld (V_CL),a
        ld a,c
        ld (V_CN),a
po_f:   ld a,(KEY+2)            ; the graphic's low byte
        cpir
        jr nz,po_miss
        push hl
        push bc
        dec hl
        ld a,l
        add a,PKH-PKL
        ld l,a
        ld a,(KEY+3)
        cp (hl)
        jr nz,po_nx
        ld a,l
        add a,PKE-PKH
        ld l,a
        ld a,(KEY)
        cp (hl)
        jr z,po_hit
po_nx:  pop bc
        pop hl
        ld a,b
        or c
        jr nz,po_f
        jr po_miss
po_hit: pop bc
        pop hl
        ld a,l
        sub (PKL&0xFF)+1        ; not-address: A = the entry (CPIR stopped one past it)
        call pbase
        jr po_ref
po_miss: ld hl,PRR              ; the class's next-victim offset
        ld a,(V_CL)
        or a
        jr z,pm_b
        inc hl
pm_b:   push hl
        ld c,(hl)               ; C = offset in the class
        ld a,(V_CN)
        ld b,a                  ; B = entries of the class
        ld h,PREF>>8
pm_l:   ld a,(V_CL)
        add a,c
        add a,PREF&0xFF
        ld l,a
        ld a,(hl)
        or a
        jr z,pm_t               ; no figure on it
        inc c
        ld a,c
        cp b
        jr c,pm_l
        ld c,0
        jr pm_l
pm_t:   ld a,c
        inc a
        cp b
        jr c,pm_w
        xor a
pm_w:   pop hl
        ld (hl),a               ; the next victim after this one
        ld a,(V_CL)
        add a,c                 ; A = the entry
        ld h,PKL>>8
        add a,PKL&0xFF
        ld l,a
        ld a,(KEY+2)
        ld (hl),a
        ld a,l
        add a,PKH-PKL
        ld l,a
        ld a,(KEY+3)
        ld (hl),a
        ld a,l
        add a,PKE-PKH
        ld l,a
        ld a,(KEY)
        ld (hl),a
        ld a,l
        sub PKE&0xFF            ; A = the entry
        call pbase
        push af
neg_cache:
        call upall              ; the figure's patterns into the entry
        pop af
po_ref: push af
        add a,PREF&0xFF
        ld l,a
        ld h,PREF>>8
        inc (hl)
        ld a,(V_S)
        add a,SPOOL&0xFF
        ld l,a
        ld h,SPOOL>>8
        pop af
        ld (hl),a
        ret

; pbase: A = pool entry -> V_PB = its first pattern (big: 6 A; small: 6 NPB + 2 (A - NPB)). A kept; F, B lost.
pbase:  push af
        cp NPB
        jr nc,pb_s
        ld b,a
        add a,a
        add a,b
        add a,a
        jr pb_w
pb_s:   add a,a
        add a,6*NPB-2*NPB       ; not-address: the small class's first pattern less 2 NPB
pb_w:   ld (V_PB),a
        pop af
        ret

; upall: every sprite the figure needs (V_NEED): its pattern uploaded (column k mod columns, block row k / columns).
; AF, BC, DE, HL lost.
upall:  call mkmask             ; every row's mask once
        xor a
ua_l:   ld (V_K),a
        call kpos
        call upload
        ld a,(V_K)
        inc a
        ld hl,V_NEED
        cp (hl)
        jr nz,ua_l
        ret

; palset: the figure's colour (V_BEST: ink, paper, bright) -> the palette offset that holds it, else the first with no
; figure on it (its index 1 = the ink and index 2 = the paper written, bright from the cell); V_PAL = offset x 16,
; SPAL[V_S], the offset's count up. AF, BC, DE, HL lost.
palset: ld a,(V_BEST)
        or 0x80                 ; not-address: a used offset's mark
        ld hl,PALK
        ld bc,16                ; not-address: palette offsets
        cpir
        jr z,ps_f
        ld hl,PALR
        ld bc,16                ; not-address: palette offsets
        xor a
        cpir
        jr z,ps_new
        ld hl,PALR+1            ; every offset in use by another colour (not seen in the recording): offset 0
ps_new: dec hl
        ld a,l
        sub PALR&0xFF
        ld e,a                  ; E = the offset
        add a,PALK&0xFF
        ld l,a
        ld a,(V_BEST)
        or 0x80                 ; not-address: a used offset's mark
        ld (hl),a
        nextreg 0x43,0x20       ; not-address: the sprite palette, written with auto-increment (the setup's)
        ld a,e
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a          ; index offset x 16 + 1: the ink, then the paper
        ld a,(V_BEST)
        ld b,a
        and 7                   ; not-address: ink
        call colb
        nextreg 0x41,a
        ld a,b
        rrca
        rrca
        rrca
        and 7                   ; not-address: paper
        call colb
        nextreg 0x41,a
        jr ps_set
ps_f:   dec hl
        ld a,l
        sub PALK&0xFF
        ld e,a                  ; E = the offset
ps_set: ld a,e
        add a,PALR&0xFF
        ld l,a
        ld h,PALR>>8
        inc (hl)
        ld a,(V_S)
        add a,SPAL&0xFF
        ld l,a
        ld h,SPAL>>8
        ld (hl),e
        ld a,e
        add a,a
        add a,a
        add a,a
        add a,a
        ld (V_PAL),a
        ret

; colb: A = colour 0-7, B = the cell (bit 6 bright) -> A = its palette byte. HL lost.
colb:   bit 6,b
        jr z,cb_n
        or 8                    ; not-address: the bright half
cb_n:   ld hl,colt
        add a,l
        ld l,a
        ld a,(hl)
        ret

; ord_ins: A = slot (its key V_NK) into the depth list after every slot whose key is not greater (back first: a
; figure lower on the screen in front; of two at the same depth the newer in front). AF, BC, DE, HL lost.
ord_ins: ld e,a
        ld a,(V_NK)
        ld d,a                  ; D = the new key
        ld hl,ORDD
        ld a,(ORDN)
        ld b,a
        or a
        jr z,oi_put
oi_l:   ld a,(hl)               ; the listed slot's depth key
        cp d
neg_depth:
        jr c,oi_n               ; listed key < new: further on
        jr z,oi_n               ; equal: the new one in front
        jr oi_at
oi_n:   inc hl
        djnz oi_l
        jr oi_put
oi_at:  push de                 ; ORD, ORDX, ORDD [i..n-1] up by one
        ld c,b
        ld b,0
        add hl,bc
        dec hl                  ; the last listed place (ORDD)
        ld d,h
        ld e,l
        inc de
        push bc
        push de
        push hl
        lddr
        pop hl
        pop de
        pop bc
        ld a,l
        sub ORDD-ORDX
        ld l,a
        ld e,a
        inc e
        push bc
        push de
        push hl
        lddr
        pop hl
        pop de
        pop bc
        ld a,l
        sub ORDX-ORD
        ld l,a
        ld e,a
        inc e
        lddr
        ld a,l
        add a,ORDD-ORD+1
        ld l,a                  ; back to the insertion place (ORDD)
        pop de
oi_put: ld (hl),d               ; ORDD
        ld a,l
        sub ORDD-ORDX
        ld l,a
        ld a,(KEY+5)
        ld (hl),a               ; ORDX
        ld a,l
        sub ORDX-ORD
        ld l,a
        ld (hl),e               ; ORD
        sub ORD&0xFF            ; A = the place
        ld hl,ORDN
        inc (hl)
        ret

; ord_del: A = slot out of the depth list (ORD, ORDX, ORDD). AF, BC, DE, HL lost.
ord_del: ld e,a
        ld hl,ORD
        ld a,(ORDN)
        or a
        ret z
        ld b,a
od_l:   ld a,(hl)
        cp e
        jr z,od_f
        inc hl
        djnz od_l
        ret
od_f:   dec b
        jr z,od_d
        ld d,h
        ld e,l
        inc hl
        ld c,b
        ld b,0
        push bc
        push de
        push hl
        ldir
        pop hl
        pop de
        pop bc
        ld a,l
        add a,ORDX-ORD
        ld l,a
        ld e,a
        dec e
        push bc
        push de
        push hl
        ldir
        pop hl
        pop de
        pop bc
        ld a,l
        add a,ORDD-ORDX
        ld l,a
        ld e,a
        dec e
        ldir
od_d:   ld hl,ORDN
        dec (hl)
        ret

; place: A = the new slot's place in the depth list: it goes on the ids right after the slot before it (id 1 at the
; front of the list); a slot after it that the new sprites reach moves up behind them, and so on, until one already
; lies beyond (the ids stay in depth order: a higher id is in front). Past id 127: every listed slot again from id 1
; and the ids beyond them hidden. AF, BC, DE, HL lost.
place:  ld (V_I),a
        ld c,a
        ld d,1                  ; D = the next free id (cur)
        or a
        jr z,pl_go
        dec a
        call ordslot            ; A = the slot before
        call slot_end
        ld d,a
pl_go:  ld a,c                  ; C = list index j
        ld hl,ORDN
        cp (hl)
        jr nc,pl_done
        call ordslot
        ld e,a                  ; E = slot t
        ld a,c
        ld hl,V_I
        cp (hl)
        jr z,pl_mv              ; the new slot itself
        ld a,e
        call sidp
        ld a,(hl)
        cp d
        jr nc,pl_done           ; already beyond the new sprites: the rest stay
pl_mv:  ld a,e
        call sprbase            ; B = t's sprites
        ld a,d
        add a,b
        jr c,pl_cmp
        cp 129                  ; not-address: ids 1-127 and the end
        jr nc,pl_cmp
        ld a,e
        call sidp
        ld (hl),d
        call wslot              ; t's sprites onto ids D..
        ld a,d
        add a,b
        ld d,a
        inc c
        jr pl_go
pl_done: ld a,(V_HIGH)
        cp d
        ret nc
        ld a,d
        ld (V_HIGH),a
        ret
pl_cmp: ld a,(V_HIGH)           ; the slots this placement already moved count: V_HIGH = max(V_HIGH, D)
        cp d
        jr nc,pl_cz
        ld a,d
        ld (V_HIGH),a
pl_cz:  ld d,1                  ; every listed slot again from id 1
        ld c,0
pl_cl:  ld a,c
        ld hl,ORDN
        cp (hl)
        jr nc,pl_ch
        call ordslot
        ld e,a
        call sprbase
        ld a,e
        call sidp
        ld (hl),d
        call wslot
        ld a,d
        add a,b
        ld d,a
        inc c
        jr pl_cl
pl_ch:  ld a,(V_HIGH)           ; the ids beyond, up to the highest written, hidden
        sub d
        jr c,pl_cx
        jr z,pl_cx
        ld b,a
        ld a,d
        push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop bc
        ld c,SPRA
pl_hh:  xor a
        out (c),a
        out (c),a
        out (c),a
        ld a,0x40               ; not-address: invisible, fifth byte on
        out (c),a
        xor a
        out (c),a
        djnz pl_hh
pl_cx:  ld a,d
        ld (V_HIGH),a
        ret

; entinfo: KEY's plotter entry one of the known -> carry, (V_W) bytes a row, (V_R) rows, (V_C) columns; else no carry.
entinfo: ld hl,ents
        ld b,NENT
ei_l:   ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld a,(KEY)
        cp e
        jr nz,ei_n
        ld a,(KEY+1)
        cp d
        jr nz,ei_n
        ld a,(hl)
        ld (V_W),a
        inc hl
        ld a,(hl)
        ld (V_R),a
        ld a,(V_W)
        cp 2                    ; not-address: 16 px: one sprite column
        ld a,1
        jr z,ei_c
        inc a
ei_c:   ld (V_C),a
        scf
        ret
ei_n:   inc hl
        inc hl
        djnz ei_l
        or a
        ret
ents:   dw SITE_LOCAL_PLOT_E16X8
        db 2,8                  ; not-address: bytes a row, rows
        dw SITE_LOCAL_PLOT_E16X16
        db 2,16                 ; not-address: bytes a row, rows
        dw SITE_LOCAL_PLOT_E16X24
        db 2,24                 ; not-address: bytes a row, rows
        dw SITE_LOCAL_PLOT_E16X32
        db 2,32                 ; not-address: bytes a row, rows
        dw SITE_LOCAL_PLOT_E24X28
        db 3,28                 ; not-address: bytes a row, rows
        dw SITE_LOCAL_PLOT_E24X16
        db 3,16                 ; not-address: bytes a row, rows
        dw SITE_LOCAL_PLOT_E24X40
        db 3,40                 ; not-address: bytes a row, rows
        dw SITE_LOCAL_PLOT_E32X16
        db 4,16                 ; not-address: bytes a row, rows

; sprbase: A = slot -> A = its first pattern + 1, B = its sprites (big: 1 + 6 slot, 6; small: 37 + 2 (slot - 6), 2).
sprbase: cp NBIG
        jr nc,sb_s
        ld b,a
        add a,a
        add a,b
        add a,a
        inc a
        ld b,SPS
        ret
sb_s:   sub NBIG
        add a,a
        add a,NBIG*SPS+1        ; not-address: the first small slot's first pattern + 1
        ld b,2                  ; not-address: sprites a small slot
        ret

; fcolour: the figure's colour cell: the attribute (flash off) most cells under its box hold in the hidden copy, the
; first to reach the count in row order on a tie. -> V_BEST. One pass counts (CNT, zero between figures), a second
; clears the counts it used. AF, BC, DE, HL lost.
fcolour: ld a,(KEY+4)           ; y
        ld b,a
        rrca
        rrca
        rrca
        and 0x1F                ; not-address: cell row
        cp 24                   ; not-address: rows on the screen
        jr c,fc_r0
        ld a,23                 ; not-address: the last row
fc_r0:  ld (V_R0),a
        ld a,(V_R)
        dec a
        add a,b
        jr c,fc_rl
        rrca
        rrca
        rrca
        and 0x1F                ; not-address: cell row
        cp 24                   ; not-address: rows on the screen
        jr c,fc_r1
fc_rl:  ld a,23                 ; not-address: the last row
fc_r1:  ld (V_R1),a
        ld a,(KEY+5)            ; x
        ld b,a
        rrca
        rrca
        rrca
        and 0x1F                ; not-address: cell column
        ld (V_C0),a
        ld c,a
        ld a,(V_W)
        add a,a
        add a,a
        add a,a
        dec a
        add a,b
        jr c,fc_cl
        rrca
        rrca
        rrca
        and 0x1F                ; not-address: cell column
        jr fc_c1
fc_cl:  ld a,31                 ; not-address: the last column
fc_c1:  sub c
        inc a
        ld (V_CW),a             ; cells a row
        ld c,0                  ; C = the best count
        call fc_rows            ; V_RN = rows; HL = the first row's first hidden cell, B = cells, D = CNT's page
        ld (V_FP),hl
fc_row: push hl
fc_cel: ld a,(hl)
        and 0x7F                ; not-address: flash off
        or CNT&0xFF             ; CNT + attribute (CNT's low byte 0x80, the attribute under 0x80)
        ld e,a
        ld a,(de)
        inc a
        ld (de),a
        cp c
        jr c,fc_nx
        jr z,fc_nx
        ld c,a                  ; a new best (strictly more: the first to reach it stays on a tie)
        ld a,e
        and 0x7F                ; not-address: the attribute
        ld (V_BEST),a
fc_nx:  inc hl
        djnz fc_cel
        pop hl
        call fc_next
        jr nz,fc_row
        call fc_rows            ; the counts back to zero
        ld hl,(V_FP)
fc_zr:  push hl
fc_z:   ld a,(hl)
        and 0x7F                ; not-address: flash off
        or CNT&0xFF
        ld e,a
        xor a
        ld (de),a
        inc hl
        djnz fc_z
        pop hl
        call fc_next
        jr nz,fc_zr
        ret
; fc_rows: V_RN = the box's rows (V_R1 - V_R0 + 1); fc_at for row V_R0. AF lost.
fc_rows: ld a,(V_R0)
        ld b,a
        ld a,(V_R1)
        sub b
        inc a
        ld (V_RN),a
        ld a,b
        jr fc_at
; fc_next: HL = a row's first cell -> the next row's, B = cells; Z when no row is left. AF lost.
fc_next: ld a,l
        add a,32                ; not-address: cells a row
        ld l,a
        jr nc,fn_h
        inc h
fn_h:   ld a,(V_CW)
        ld b,a
        ld a,(V_RN)
        dec a
        ld (V_RN),a
        ret
; fc_at: A = cell row -> HL = its hidden cell at column V_C0, B = V_CW, D = CNT's high byte. AF lost.
fc_at:  ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(V_C0)
        or l
        ld l,a                  ; 32 row + column
        ld a,h
        add a,(HW_ATTR-HW_SCREEN)>>8
        ld h,a                  ; the hidden cell (slot 0)
        ld a,(V_CW)
        ld b,a
        ld d,CNT>>8
        ret

; show: slot (V_S), size (V_W, V_R, V_C), KEY's place: each sprite of the slot (column k mod columns, block row k /
; columns) into SATTR with the pool entry's patterns (V_PB) and the palette offset (V_PAL).
show:   ld a,(V_S)
        call sprbase
        ld a,b
        ld (V_N),a
        xor a
sw_k:   ld (V_K),a
        call one
        ld a,(V_K)
        inc a
        ld hl,V_N
        cp (hl)
        jr nz,sw_k
        ret

; mkmask: the figure's graphic (KEY+2), V_R rows of V_W bytes -> MBUF + 4 row: each row's mask bytes. AF, BC, DE,
; HL lost.
mkmask: ld hl,(KEY+2)
        ld de,MBUF
        ld a,(V_R)
        ld b,a
mk_l:   call rowmask
        ld a,(V_W)
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a
        ld a,e
        add a,4                 ; not-address: MBUF bytes a row
        ld e,a
        djnz mk_l
        ret

; kpos: sprite (V_K) -> (V_COL), (V_BR). A, F lost.
kpos:   ld a,(V_C)
        cp 2                    ; not-address: two columns
        ld a,(V_K)
        jr z,kp_2
        ld (V_BR),a
        xor a
        ld (V_COL),a
        ret
kp_2:   push af
        and 1
        ld (V_COL),a
        pop af
        srl a
        ld (V_BR),a
        ret

; one: sprite (V_K) of slot (V_S): its 5 attribute bytes at SATTR + 32 slot + 5 k (hidden: 0, 0, 0, 0x40, 0).
one:    ld a,(V_S)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(V_K)
        ld b,a
        add a,a
        add a,a
        add a,b
        ld e,a
        ld d,SATTR>>8
        add hl,de
        ex de,hl                ; DE = the sprite's attribute bytes
        call kpos
        ld a,(V_BR)
        add a,a
        add a,a
        add a,a
        add a,a
        ld c,a                  ; C = 16 * block row
        ld a,(V_R)
        dec a
        cp c
        jr c,oh_w               ; no row of this block
        ld a,(KEY+4)
        add a,c
        jr c,on_hide
        add a,32                ; not-address: sprite y offset
        jr c,on_hide            ; past line 223: not shown (the clip ends at line 191)
        ld (V_Y),a
        ld a,(V_COL)
        or a
        ld l,0
        jr z,on_x
        ld l,16                 ; not-address: second column
on_x:   ld a,(KEY+5)
        ld h,0
        add a,l
        jr nc,on_x1
        inc h
on_x1:  add a,32                ; not-address: sprite x offset
        jr nc,on_x2
        inc h
on_x2:  ld (de),a               ; x
        inc de
        ld a,(V_Y)
        ld (de),a               ; y
        inc de
        ld a,(V_PAL)
        or h
        ld (de),a               ; palette offset, x bit 8
        inc de
        call patno
        ld b,a
        srl a
        or 0xC0                 ; not-address: visible, fifth byte on, pattern p / 2
        ld (de),a
        inc de
        ld a,b
        and 1
        rrca
        rrca                    ; N6 = p AND 1
        or 0x80                 ; not-address: 4-bit pattern
        ld (de),a
        ret
on_hide:
oh_w:   xor a
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld (de),a
        inc de
        ld a,0x40               ; not-address: invisible, fifth byte on
        ld (de),a
        inc de
        xor a
        ld (de),a
        ret

; patno: A = pattern number of sprite (V_K): the pool entry's first (V_PB) + k. F lost.
patno:  push bc
        ld a,(V_PB)
        ld b,a
        ld a,(V_K)
        add a,b
        pop bc
        ret

; upload: pattern of sprite (V_K): 16 lines of the graphic from block row (V_BR), column (V_COL): column 0 is
; graphic bytes 0-1, column 1 bytes 2 (24 px) or 2-3 (32 px); each line's mask from its whole graphic row.
upload: push de
        call patno
        srl a
        jr nc,up_lo
        or 0x80                 ; not-address: second half of the 8-bit slot
up_lo:  ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(V_W)
        ld e,a
        ld d,0                  ; DE = bytes a row
        ld a,(V_BR)
        add a,a
        add a,a
        add a,a
        add a,a
        ld c,a                  ; C = first line
        ld hl,(KEY+2)
        or a
        jr z,up_s1
        ld b,a
up_s0:  add hl,de
        djnz up_s0
up_s1:  ld b,16                 ; not-address: lines a pattern
up_row: ld a,(V_R)
        dec a
        cp c
        jr c,up_zero            ; past the graphic's last row
        push hl
        push de
        push bc
        ld a,(V_COL)
        add a,a
        ld e,a
        ld d,0
        add hl,de               ; the column's first graphic byte
        ld a,c
        add a,a
        add a,a
        add a,e
        ld e,a
        ld d,MBUF>>8            ; DE = MBUF + 4 row + 2 column (mkmask's)
        ex de,hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ex de,hl                ; E = its mask, D = the next byte's mask
        ld a,(hl)
        push de
        call pix4
        pop de
        ld e,d
        inc hl
        ld a,(V_COL)
        or a
        jr z,up_two
        ld a,(V_W)
neg_w32:
        cp 4                    ; not-address: 32 px: column 1 has a second byte
        jr z,up_two
        xor a
        ld e,a
        jr up_two1
up_two: ld a,(hl)
up_two1: call pix4
        pop bc
        pop de
        pop hl
        add hl,de
        inc c
        djnz up_row
        pop de
        ret
up_zero: push bc
        ld b,8                  ; not-address: bytes of an empty line
        xor a
up_z:   out (PATP),a
        djnz up_z
        pop bc
        inc c
        djnz up_row
        pop de
        ret

; rowmask: HL = a graphic row, (V_W) bytes -> (DE)[i] = the row's span (its first to its last ink pixel) AND NOT the
; ink. BC, DE, HL, IX kept; AF lost. (m OR ink) XOR ink = m AND NOT ink: no register to spare for the complement.
rowmask: ld a,(V_W)
        cp 2                    ; not-address: 16 px rows: the span from the two bytes at once
        jr nz,rm_gen
        push bc
        push hl
        ld b,(hl)
        inc hl
        ld c,(hl)               ; B, C = the row's two bytes
        ld h,LFILL>>8
        ld a,b
        or a
        jr z,r2_0               ; no ink in the first byte
        ld l,b
        ld a,(hl)               ; the first byte from its first ink pixel
        inc h                   ; RFILL
        inc c
        dec c
        jr nz,r2_b
        and (hl)                ; ink only in the first byte: both fills
        or b
        xor b
        ld (de),a
        inc de
        xor a
        ld (de),a
        dec de
        jr r2_x
r2_b:   or b
        xor b
        ld (de),a
        ld l,c
        ld a,(hl)               ; the second byte up to its last ink pixel
        or c
        xor c
        inc de
        ld (de),a
        dec de
        jr r2_x
r2_0:   ld (de),a               ; A = 0: no span in the first byte
        or c
        jr z,r2_z
        ld l,c
        ld a,(hl)
        inc h
        and (hl)                ; ink only in the second byte: both fills
        or c
        xor c
r2_z:   inc de
        ld (de),a
        dec de
r2_x:   pop hl
        pop bc
        ret
rm_gen: push bc
        push ix
        push de
        push hl
        ld a,(V_W)
        ld b,a
        ld c,0xFF               ; not-address: C = first ink byte (none yet)
        ld d,0                  ; D = last ink byte
        ld e,0
rm_f:   ld a,(hl)
        or a
        jr z,rm_n
        ld a,c
        inc a
        jr nz,rm_s
        ld c,e
rm_s:   ld d,e
rm_n:   inc hl
        inc e
        djnz rm_f
        ld ixl,c                ; IXL = first (0xFF none: every byte is before it)
        ld ixh,d                ; IXH = last
        pop hl
        pop de
        push de
        push hl
        ld a,(V_W)
        ld b,a
        ld c,0
rm_m:   ld a,c
        cp ixl
        jr c,rm_0
        jr z,rm_first
        cp ixh
        jr z,rm_last
        jr nc,rm_0
        ld a,0xFF               ; not-address: inside the span
        jr rm_st
rm_first: push hl
        ld l,(hl)
        ld h,LFILL>>8
        cp ixh
        ld a,(hl)
        jr nz,rm_f1
        inc h
        and (hl)                ; the first and the last ink byte: both fills
rm_f1:  pop hl
        jr rm_st
rm_last: push hl
        ld l,(hl)
        ld h,RFILL>>8
        ld a,(hl)
        pop hl
        jr rm_st
rm_0:   xor a
rm_st:  or (hl)
        xor (hl)                ; not the ink
        ld (de),a
        inc hl
        inc de
        inc c
        djnz rm_m
        pop hl
        pop de
        pop ix
        pop bc
        ret

; pix4: A = 8 ink pixels, E = 8 mask pixels -> 4 pattern bytes: ink nibble 1, mask nibble 2 (the palette offset
; gives both colours), else 0 (transparent). HL kept; A, F, DE lost (both callers keep theirs).
pix4:   push hl
neg_brk:
        or 0                    ; not-address: the ink as it is
        ld l,a
        ld h,P4TAB>>10
neg_pix:
        add hl,hl
        add hl,hl               ; HL = P4TAB + 4 * ink
neg_mask:
        ld a,e                  ; the mask
        ex de,hl
        ld l,a
        ld h,P4TAB>>10
        add hl,hl
        add hl,hl               ; P4TAB + 4 * mask (each nibble doubled: index 2, the paper)
        ex de,hl
        ld a,(de)
        add a,a
        or (hl)
        out (PATP),a
        inc l
        inc e
        ld a,(de)
        add a,a
        or (hl)
        out (PATP),a
        inc l
        inc e
        ld a,(de)
        add a,a
        or (hl)
        out (PATP),a
        inc l
        inc e
        ld a,(de)
        add a,a
        or (hl)
        out (PATP),a
        pop hl
        ret

        ALIGN 16
colt:                           ; Spectrum colours 0-15 as palette bytes (the setup's)
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF

        ds P4TAB-$,0
p4tab:                          ; byte k of entry v: left pixel (bit 7-2k) nibble 0x10, right pixel (bit 6-2k) 0x01
p4v = 0
        DUP 256
        db (p4v>>7&1)*0x10|(p4v>>6&1),(p4v>>5&1)*0x10|(p4v>>4&1),(p4v>>3&1)*0x10|(p4v>>2&1),(p4v>>1&1)*0x10|(p4v&1)
p4v = p4v + 1
        EDUP
lfill:                          ; bits from the highest set bit down to bit 0
p4v = 0
        DUP 256
        db p4v|p4v>>1|p4v>>2|p4v>>3|p4v>>4|p4v>>5|p4v>>6|p4v>>7
p4v = p4v + 1
        EDUP
rfill:                          ; bits from the lowest set bit up to bit 7
p4v = 0
        DUP 256
        db (p4v|p4v<<1|p4v<<2|p4v<<3|p4v<<4|p4v<<5|p4v<<6|p4v<<7)&255
p4v = p4v + 1
        EDUP
pcode_end:

; ---- start-up, called once by the stub (its own bank, at the stub's setup origin) ------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  jp st_go                ; the snapshot's PC (0xD03B) falls in the filler below: no instruction of the
                                ; setup starts there, so the boot check stops at the game's own start
; st_col: A = Spectrum colour 0-15 -> its palette byte written (auto-increment). AF lost.
st_col: push hl
        ld hl,colours
        add a,l
        ld l,a
        jr nc,sc_n
        inc h
sc_n:   ld a,(hl)
        nextreg 0x41,a
        pop hl
        ret
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
        ds 0xD048-$,0           ; not-address: filler over the snapshot's PC, never run
st_go:  nextreg 0x43,0x20       ; sprite palette 0, written with auto-increment
        ld d,0                  ; offset o (ink + 8 bright): index 1 = the ink, index 2 + p = paper p, the same bright
st_c:   ld a,d
        add a,a
        add a,a
        add a,a
        add a,a
        inc a
        nextreg 0x40,a          ; index o * 16 + 1, then auto-increment
        ld a,d
        call st_col             ; the ink
        ld a,d
        and 8                   ; not-address: the bright half
        ld e,a
        ld b,8                  ; not-address: paper colours
st_p:   ld a,e
        call st_col
        inc e
        djnz st_p
        inc d
        ld a,d
        cp 16                   ; not-address: palette offsets
        jr nz,st_c
        nextreg 0x4B,0          ; index 0 transparent
        xor a
st_h:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128                  ; not-address: sprites
        jr nz,st_h
        nextreg 0x15,0x01       ; sprites on, over the ULA, clipped to the paper; higher ids in front
        ld bc,HW_PORT_NEXT_REG_SELECT   ; the hidden copy starts as a copy of the attribute file
        ld a,0x55               ; not-address: slot 5 (the stub's code and stack are elsewhere)
        out (c),a
        inc b
        in a,(c)
        push af
        nextreg 0x55,SHPAGE
        ld hl,HW_ATTR
        ld de,0xA000+HW_ATTR-HW_SCREEN  ; not-address: SHPAGE seen at slot 5, at the cell's own offset
        ld bc,0x300             ; not-address: the attribute file's size
        ldir
        pop af
        nextreg 0x55,a
        ret
setup_end:

        SAVEBIN "bcb_rom.bin",e_paint,rom_end-e_paint
        SAVEBIN "bcb_setup.bin",setup,setup_end-setup
        SAVEBIN "bcb_page.bin",pcode,pcode_end-pcode

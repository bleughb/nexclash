; Soldier of Fortune (1988, 48K) - figures as hardware sprites OVER the game's own XOR figures
; (card patch.xor-overlay-keep-ula). Every ULA write stays as the original: the plotters XOR onto the screen and
; paint the figure cells as before (no colour change in this build).
; The renderer (local.scene.entry) draws the scenery a tile row at a time and runs the figure list between rows; the
; list loop (local.list.next) dispatches one entry at local.list.dispatch (JP (IX) to the entry's plotter) and every
; plotter ends with a JP back to the list loop. So one figure's plot runs from the dispatch to the next list loop
; head, with interrupts off, and the plotter uses SP as a data pointer.
;   dispatch : copy the screen window at DE (WIN_W bytes x WIN_H rows, the low byte wrapping as the plotters' INC E)
;   loop head: XOR the window with that copy = exactly the pixels the plot toggled = the figure's ink; upload it as
;              SPR_W x SPR_H 16 x 16 4-bit patterns and show them in the entry's ink colour
;   scene entry and the clear: hide every figure sprite (the next pass redraws the scenery over the old figures)
; No hook writes the game's stack: each maps its own Next page at slot 4 by NEXTREG (no register, no flag changed),
; keeps the game's SP there and runs on its own stack in that page. Hooks live in alt ROM image 1.
; No game address in this file: SITE_* come from docs/sites/soldier_of_fortune_1988_firebird.json, HW_* from hwaddr.

        DEVICE ZXSPECTRUMNEXT
        INCLUDE "lib/hlib_speed.asm"

HKPAGE  EQU 26                  ; not-address: Next page of the hooks' own RAM (bank 13, first half)
LOPAGE  EQU 4                   ; not-address: slot 4's own page in a 48K game (bank 2, first half)
MMU4    EQU HW_NR_MMU0+4
SLOT4   EQU 4*0x2000            ; not-address: where slot 4 starts in the CPU's view
V_SP    EQU SLOT4+0x00          ; not-address: the game's SP while a hook runs (offsets in the hook page)
V_PEND  EQU SLOT4+0x02          ; not-address: 1 = a dispatched figure's window is saved, its sprite not yet shown
V_N     EQU SLOT4+0x03          ; not-address: figures shown since the last scene entry or clear
V_USED  EQU SLOT4+0x04          ; not-address: sprites in use (V_N x SPR_N)
V_DE    EQU SLOT4+0x06          ; not-address: the dispatched figure's screen address
V_OVF   EQU SLOT4+0x08          ; not-address: figures past MAXFIG (counted, left to the ULA)
V_PAL   EQU SLOT4+0x0A          ; not-address: palette offset << 4 of the figure being shown
V_Y     EQU SLOT4+0x0B          ; not-address: the figure's top sprite row, sprite coordinates
V_X     EQU SLOT4+0x0C          ; not-address: the figure's left sprite column, sprite coordinates (9 bits)
V_K     EQU SLOT4+0x0E          ; not-address: the figure's first sprite and pattern number
SAVE    EQU SLOT4+0x100         ; not-address: the saved window, WIN_W x WIN_H bytes
DIFF    EQU SLOT4+0x200         ; not-address: the window's toggled bits (same low byte as SAVE + 0x100)
TABLE   EQU SLOT4+0x400         ; not-address: a byte -> four 4-bit pattern bytes (ink = index 1), built by the engine
STACK   EQU SLOT4+0x1000        ; not-address: top of the hooks' own stack
WIN_W   EQU 6                   ; not-address: window width in bytes (plots measured up to 4)
WIN_H   EQU 32                  ; not-address: window height in rows (plots measured up to 24)
SPR_W   EQU 3                   ; not-address: sprites across a window (48 pixels)
SPR_H   EQU 2                   ; not-address: sprites down a window (32 rows)
SPR_N   EQU SPR_W*SPR_H
MAXFIG  EQU 21                  ; not-address: 21 x 6 = 126 sprites and patterns
PATPORT EQU 0x5B                ; not-address: sprite pattern upload port (low byte)
OFFSCR  EQU HIGH HW_ATTR        ; not-address: high byte just past the pixel area

        MACRO ENTER
        nextreg MMU4,HKPAGE
        ld (V_SP),sp
        ld sp,STACK
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN_SP        ; the caller's speed kept on the hooks' own stack, then 28 MHz
        ENDM
        MACRO LEAVE
        HLIB_SPEED_OUT_SP
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg MMU4,LOPAGE
        ENDM

        ORG 0x386E
; ---- local.list.dispatch: LD (list_ptr),SP / JP (IX) ----------------------------------------------------------------
e_disp: ld (SITE_LOCAL_VAR_LIST_PTR),sp     ; as the game (SP = the next entry)
        ENTER
        call fig_start
        LEAVE
        jp (ix)

; ---- local.list.next: LD HL,(list_ptr) displaced; every plot ends here, so does the list's first entry --------------
e_next: ENTER
        call fig_end
        pop af                          ; LEAVE written out for the negative control's label
neg_spd: nextreg 0x07,a
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(V_SP)
        nextreg MMU4,LOPAGE
        ld hl,(SITE_LOCAL_VAR_LIST_PTR)
        jp SITE_LOCAL_LIST_NEXT+3

; ---- local.scene.entry: LD (scene_sp),SP displaced; a new pass redraws the scenery: hide the figures ---------------
e_scene: ld (SITE_LOCAL_VAR_SCENE_SP),sp
        ENTER
neg_scene:
        call hide_used
        LEAVE
        jp SITE_LOCAL_SCENE_ENTRY+4

; ---- local.clear.pixels: LD HL,screen displaced; the whole screen is cleared: hide the figures ----------------------
e_clear: ENTER
neg_clear:
        call hide_used
        LEAVE
        ld hl,HW_SCREEN
        jp SITE_LOCAL_CLEAR_PIXELS+3

; DE = the figure's screen address. Save the window, or mark nothing pending (off the pixel area, or too many figures).
fig_start:
        ld a,d
        sub HIGH HW_SCREEN
        cp OFFSCR-HIGH HW_SCREEN
        jr nc,.off
        ld a,(V_N)
        cp MAXFIG
        jr nc,.full
        ld (V_DE),de
        ld a,1
        ld (V_PEND),a
        ex de,hl
        ld de,SAVE
        ld b,WIN_H
.row:   push hl
        ld c,WIN_W
.col:   ld a,(hl)
        ld (de),a
        inc e
        inc l
        dec c
        jr nz,.col
        pop hl
        call down
        jr c,.zero
        djnz .row
        ret
.zero:  dec b                   ; rows past the bottom of the screen: nothing there
        ret z
.z1:    ld c,WIN_W
        xor a
.z2:    ld (de),a
        inc e
        dec c
        jr nz,.z2
        djnz .z1
        ret
.full:  ld hl,(V_OVF)
        inc hl
        ld (V_OVF),hl
.off:   xor a
        ld (V_PEND),a
        ret

; HL = the screen row below (screen address order); carry set when that is past the pixel area.
down:   inc h
        ld a,h
        and 7
        ret nz
        ld a,l
        add a,32
        ld l,a
        jr c,.t
        ld a,h
        sub 8
        ld h,a
        or a
        ret
.t:     ld a,h
        cp OFFSCR
        ccf
        ret

; After a plot: the toggled bits of the window become sprites V_K .. V_K+5 in the entry's ink.
fig_end:
        ld a,(V_PEND)
        or a
        ret z
        xor a
        ld (V_PEND),a
        ld hl,(V_DE)
        ld de,SAVE
        ld b,WIN_H
.row:   push hl
        ld c,WIN_W
.col:   ld a,(de)
        xor (hl)
        inc d
        ld (de),a
        dec d
        inc e
        inc l
        dec c
        jr nz,.col
        pop hl
        call down
        jr c,.zero
        djnz .row
        jr .pat
.zero:  dec b
        jr z,.pat
.z1:    ld c,WIN_W
.z2:    xor a
        inc d
        ld (de),a
        dec d
        inc e
        dec c
        jr nz,.z2
        djnz .z1
.pat:   ld a,(V_N)              ; first sprite / pattern: 6 x n (even: the 4-bit pattern starts a 256-byte slot)
        ld b,a
        add a,a
        add a,b
        add a,a
        ld (V_K),a
        rrca
        and 0x7F
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld de,DIFF
        ld a,SPR_H
.sj:    push af
        push de
        ld a,SPR_W
.si:    push af
        push de
        ld a,16
.sr:    push af
        ld a,(de)
        call emit
        inc e
        ld a,(de)
        call emit
        ld a,e
        add a,WIN_W-1
        ld e,a
        pop af
        dec a
        jr nz,.sr
        pop de
        inc e
        inc e
        pop af
        dec a
        jr nz,.si
        pop de
        ld a,e
        add a,16*WIN_W
        ld e,a
        pop af
        dec a
        jr nz,.sj
        ld a,(SITE_LOCAL_VAR_FIG_ATTR)  ; palette offset = ink + 8 x BRIGHT
        ld b,a
        and 7
        bit 6,b
        jr z,.nb
        or 8
.nb:    rlca
        rlca
        rlca
        rlca
        ld (V_PAL),a
        ld de,(V_DE)            ; y = the pixel row of DE, x = its column x 8; both + 32 (sprite coordinates)
        ld a,d
        and 0x18
        rlca
        rlca
        rlca
        ld c,a
        ld a,e
        and 0xE0
        rrca
        rrca
        or c
        ld c,a
        ld a,d
        and 7
        or c
neg_y:  add a,32
        ld (V_Y),a
        ld a,e
        and 31
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,32
        add hl,bc
        ld (V_X),hl
        ld a,(V_K)
        ld e,a
        ld a,(V_Y)
        ld d,a
        ld b,SPR_H
.aj:    ld hl,(V_X)
        ld c,SPR_W
.ai:    ld a,e
        nextreg 0x34,a
        ld a,l
        nextreg 0x35,a
        ld a,d
        nextreg 0x36,a
        ld a,(V_PAL)
        or h
        nextreg 0x37,a
        ld a,e
        srl a
        or 0xC0
        nextreg 0x38,a
        ld a,e
        and 1
        rrca
        rrca
        or 0x80
        nextreg 0x39,a
        push bc
        ld bc,16
        add hl,bc
        pop bc
        inc e
        dec c
        jr nz,.ai
        ld a,d
        add a,16
        ld d,a
        djnz .aj
        ld a,(V_N)
        inc a
        ld (V_N),a
        ld a,e
        ld (V_USED),a
        ret

; A = 8 pixels -> four pattern bytes through TABLE
emit:   ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld a,h
        add a,HIGH TABLE
        ld h,a
        ld c,PATPORT
        outi
        outi
        outi
        outi
        ret

hide_used:
        ld a,(V_USED)
        or a
        jr z,.done
        ld b,a
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
.done:  xor a
        ld (V_USED),a
        ld (V_N),a
        ld (V_PEND),a
        ret
rom_end:

; ---- start-up, called once by the stub --------------------------------------------------------------------------
        ORG 0xD000              ; not-address: the loader stub's setup origin, outside game memory
setup:  nextreg 0x43,0x20       ; sprite palette 0
        ld hl,colours           ; offset n, index 1 = Spectrum colour n (BRIGHT for n >= 8)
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
        cp 16
        jr nz,.c
        nextreg 0x4B,0          ; 4-bit transparency: index 0
        xor a
.h:     nextreg 0x34,a          ; every sprite hidden
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2          ; sprite clip window = the ULA screen
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites visible, not over the border, on top
        ret
colours:
        db 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6
        db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
setup_end:

        SAVEBIN "sf_rom.bin",0x386E,rom_end-0x386E
        SAVEBIN "sf_setup.bin",0xD000,setup_end-0xD000   ; not-address: the stub's setup origin

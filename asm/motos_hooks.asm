; Motos (Mastertronic Added Dimension, 128K tape, played in 48K mode): every figure as a hardware sprite over the game's own screen.
; Engine nexclash/motos.py, facts games/motos.md; game addresses are SITE_* names (docs/sites/motos.json).
; The game ORs its figures into a ring buffer (24 bytes x 192 lines), copies it to the screen and writes back what each
; figure covered. Here the drawers run as they did but for their stores (NOP): the buffer holds no figure. Hooks note the
; figures at the drawers, forget them at the restores, and show the noted ones as sprites behind the copy.
; Entries: free bytes of the 48K ROM (the build's own alt ROM image). The rest: a page at slot 0 with its own stack and its
; own IM 2 table, the lists' page at slot 1. No hook holds interrupts off.
; Floor or black space is told cell by cell from the screen's colours: a figure's ring (value 3 in its picture) shows over
; space only, in dark white; lines alone are black over floor, white over space. A piece over one kind of ground is a picture
; made at the start, sent through a table; a piece over both is made in play, each dot by the cell it stands in.
; "Busy-screen slowdown fix" (v_turbo, off by default): a drawer or restore runs at 28 MHz and gives the speed back behind it.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_TAB  EQU 27                                  ; not-address: the pictures' lists and what is loaded where, at slot 1
PG_PAT  EQU 28                                  ; not-address: the pictures' patterns, 64 a page, at slot 1 while one is loaded
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
I_GAME  EQU 0xBE                                ; not-address: the game's I
I_HOOK  EQU 0x01                                ; not-address: I while the hooks' page is mapped
MOST    EQU 42                                  ; not-address: figures the list holds
ITEM    EQU 6                                   ; not-address: entry(2), place(2), turns(1), kind(1)
PLACES  EQU 112                                 ; not-address: pattern places of the figures
COVERS  EQU 16                                  ; not-address: the places behind them: printed cells over figures
PAL_COVER EQU 8 * 16                            ; not-address: the palette block of the screen's own sixteen colours
SCREEN_COLOURS EQU 0x5800                       ; not-address: the screen's colours: which cells are floor, which black space
; the lists' page in slot 1: (key, entry) sorted by key, the entries, the pieces; behind them two bytes a pattern: its place
; as it shows over floor, over space, if that place's note still names it; then the hooks' own notes, all of them zero or 0xFF
; at the start:
t_keys  EQU SLOT1
t_places EQU SLOT1 + 0x1000                     ; not-address
t_area  EQU SLOT1 + 0x1500                      ; not-address: which grounds lie near each cell, 32 a row as the screen (areas)
t_last  EQU SLOT1 + 0x1800                      ; not-address: the list at the last picture, 8 a figure: item, first sprite, sprites
t_slot  EQU SLOT1 + 0x1980                      ; not-address: 8 a pattern place: what it holds (0xFF: nothing)
t_stamp EQU SLOT1 + 0x1D00                      ; not-address: a byte a place: the picture that last showed it
t_of    EQU SLOT1 + 0x1D80                      ; not-address: a byte a sprite: its place
t_hash  EQU SLOT1 + 0x1E00                      ; not-address: pieces made for two grounds: the place to look at
t_known EQU SLOT1 + 0x1F00                      ; not-address: the tiles' colours at the last picture, 16 a row
; an entry: pieces, palette block, width, page of its table over space, first pattern (2), pieces' list (2), lines
BUFFER  EQU SITE_LOCAL_BUFFER
BUFLEN  EQU 24 * 192                            ; not-address
        INCLUDE "lib/hlib_speed.asm"

; what the original's R gets from a site to where the game goes on, less the hook's fetches (measured by the verify)
D_D2  EQU 84 ; not-address: R
D_D2M  EQU 84 ; not-address: R
D_D3  EQU 84 ; not-address: R
D_D3M  EQU 84 ; not-address: R
D_D4  EQU 84 ; not-address: R
D_D4M  EQU 84 ; not-address: R
D_R2  EQU 84 ; not-address: R
D_R3  EQU 84 ; not-address: R
D_R4  EQU 84 ; not-address: R
D_SPIKE  EQU 84 ; not-address: R
D_CLEAR  EQU 84 ; not-address: R
D_CLS  EQU 84 ; not-address: R
D_COPY  EQU 82 ; not-address: R
D_COPY2 EQU 84 ; not-address: R
D_PRINT  EQU 84 ; not-address: R
T_SLOW_M1 EQU 8                                 ; not-address: fetches of t_slow, which the drawer's RET runs

; =============================== entries, in the alt ROM ===============================
        MACRO STUB handler
        call enter
        call handler
        call leave
        ENDM
        ORG ROM_ORG
t_d2:   STUB h_d2
        exx
        ld a,(SITE_LOCAL_VAR_LINES)
        jp SITE_LOCAL_DRAW_TWO + 4
t_d2m:  STUB h_d2m
        inc hl
        exx
        ld a,(SITE_LOCAL_VAR_LINES)
        jp SITE_LOCAL_MIRRORED_TWO + 5
t_d3:   STUB h_d3
        exx
        ld a,(SITE_LOCAL_VAR_LINES)
        jp SITE_LOCAL_DRAW_THREE + 4
t_d3m:  STUB h_d3m
        inc hl
        inc hl
        exx
        ld a,(SITE_LOCAL_VAR_LINES)
        jp SITE_LOCAL_MIRRORED_THREE + 6
t_d4:   STUB h_d4
        exx
        ld a,(SITE_LOCAL_VAR_LINES)
        jp SITE_LOCAL_DRAW_FOUR + 4
t_d4m:  STUB h_d4m
        inc hl
        inc hl
        inc hl
        exx
        ld a,(SITE_LOCAL_VAR_LINES)
        jp SITE_LOCAL_MIRRORED_FOUR + 7
t_r2:   STUB h_r2
        ld a,(SITE_LOCAL_VAR_LINES)
        jp SITE_LOCAL_RESTORE_TWO + 3
t_r3:   STUB h_r3
        ld a,(SITE_LOCAL_VAR_LINES)
        jp SITE_LOCAL_RESTORE_THREE + 3
t_r4:   STUB h_r4
        ld a,(SITE_LOCAL_VAR_LINES)
        jp SITE_LOCAL_RESTORE_FOUR + 3
t_spike: STUB h_spike
        ld ix,SITE_LOCAL_SPIKE_LIST
        jp SITE_LOCAL_SPIKES + 4
t_clear: STUB h_clear
        ld hl,BUFFER
        jp SITE_LOCAL_CLEAR + 3
t_cls:  STUB h_cls
        ld hl,0x4000                            ; not-address: the screen, as the game's own instruction
        jp SITE_LOCAL_CLS + 3
t_copy: call SITE_LOCAL_COPY_BODY
        STUB h_copy
neg_ix: nop                                     ; (planted fault: IX lost)
        nop
        ret
t_copy2: call SITE_LOCAL_COPY_ROWS
        STUB h_copy2
        ret
t_print: STUB h_print
        ld a,(SITE_LOCAL_VAR_COLOUR)
        ret
; behind a drawer at 28 MHz (the option): the speed it had, from the game's stack; every register and flag kept
t_slow: ex (sp),hl
        push af
        ld a,h
        nextreg 0x07,a
        pop af
        pop hl
        ret
enter:  nextreg 0x50,PG_HOOK
        jp enter2
leave_rom:
        nextreg 0x50,0xFF
        ret
; the game's interrupt routine, with the ROM at both slots and the game's I
isr_rom: nextreg 0x50,0xFF
        push af
        ld a,I_GAME
        ld i,a
        pop af
        call SITE_LOCAL_ISR_VECTOR
        di                                      ; (the routine's own EI: not between here and the page)
        push af
        ld a,I_HOOK
        ld i,a
        pop af
        nextreg 0x50,PG_HOOK
        jp isr_back
rom_end:

; =============================== the hooks' page ===============================
        ORG 0x0000                              ; not-address: slot 0
code:
v_speed: db 0
v_fast: db 0
v_s1:   db 0xFF
v_r:    ds 4
v_sp:   dw 0
v_hl:   dw 0
v_isp:  dw 0
v_turbo: db 0                                   ; the option "Busy-screen slowdown fix"
v_slow: db 0                                    ; this hook left the speed at 28 MHz
v_cnt:  db 0                                    ; figures noted
v_was:  db 0                                    ; sprites on show
v_n:    db 0
v_show: db 1                                    ; this picture's number, 2-255
v_hand: db 0                                    ; the place given out last
v_all:  db 1                                    ; the ground changed: no figure's sprites stay as they are
v_text: db 0                                    ; the screen was written past the copies
v_fresh: db 0                                   ; cells printed since the last picture
v_last: db 0                                    ; figures at the last picture
v_spk:  dw 0                                    ; the spike block's entry
v_near: db 0                                    ; sprites near a printed row
v_at:   db 0
v_x:    dw 0
v_y:    dw 0
v_bx:   dw 0
v_by:   dw 0
v_wide: dw 0
v_high: dw 0
v_turns: db 0
v_pal:  db 0
v_left: db 0
v_place: db 0
v_pat:  dw 0                                    ; the piece's pattern
v_fl:   db 0                                    ; which cells lie under it: 1 floor, 2 space
v_dx:   db 0                                    ; its first dot in its first cell, across and down
v_dy:   db 0
v_over: db 0                                    ; the page of the piece's table over space
v_pc:   dw 0                                    ; the pieces' list
v_cx:   dw 0
v_cy:   dw 0
v_bad:  db 0                                    ; draws of an unlisted picture, or no room in the list
v_cover: db 0                                   ; printed cells covered in this picture
v_row:  db 0
v_col:  db 0
v_two:  db 0                                    ; which of the two cells are printed
v_attr: db 0

        ds 0x100 - $                            ; not-address: the IM 2 table of I_HOOK: 257 bytes of 3
        ds 257,3                                ; not-address
        DEFINE HLIB_R_ISR isr_wrap
HLIB_V_R EQU v_r
RSET    EQU 32                                  ; not-address: hlib_r_isr - hlib_r_set, asserted below
        ds 0x303 - RSET - $                     ; not-address: so that hlib_r_isr stands where the table's vector points
        INCLUDE "lib/hlib_r.asm"
        ASSERT hlib_r_isr - hlib_r_set == RSET
        ASSERT hlib_r_isr == 0x303              ; not-address: the vector of I_HOOK

; The game's routine for an interrupt inside a hook (called by hlib_r_isr). Every path fetches the same: ISR_OWN = the fetches from
; here through the LD A,R at the end (the routine's own not counted) and the two behind LD R,A, taken off R there.
ISR_OWN EQU 55                                  ; not-address: fetches
isr_wrap:
        ld (v_isp),sp
        push af
        ld a,(v_fast)
        or a
        jr z,.s1
        ld a,(v_speed)                          ; the game's speed
        nextreg 0x07,a
        jr .s2
.s1:    nop
        nop
        nop
        nop
.s2:    ld a,(v_isp + 1)
        cp 0x20                                 ; not-address: on a stack in this page?
        jr nc,.own
        pop af
        ld sp,(v_sp)                            ; the game's stack: this page goes
        jr .go
.own:   pop af
        nop
        nop
        nop
.go:    nextreg 0x51,0xFF
        jp isr_rom
isr_back:
        push af
        ld a,(v_s1)
        nextreg 0x51,a
        ld a,(v_fast)
        or a
        jr z,.t1
        nextreg 0x07,3
        jr .t2
.t1:    nop
        nop
        nop
.t2:    pop af
        ld sp,(v_isp)
        push af
        ld a,r
        sub ISR_OWN
        ld r,a
        pop af
        ret

; the way in, shared: I on this page's table, 28 MHz, R kept, the hooks' own stack. The caller's registers are untouched.
enter2: push af
        ld a,I_HOOK
        ld i,a
        pop af
        HLIB_SPEED_IN v_speed
        HLIB_R_IN
        push af
        ld a,1
        ld (v_fast),a
        pop af
        ld (v_hl),hl
        pop hl                                  ; back into the entry
        ld (v_sp),sp
        ld sp,HSTACK
        push hl
        ld hl,(v_hl)
        ret
leave:  ld (v_hl),hl
        pop hl
        ld sp,(v_sp)
        push hl
        ld hl,(v_hl)
        HLIB_R_OUT
        push af
        ld a,I_GAME
        ld i,a
        xor a
        ld (v_fast),a
        ld a,(v_speed)
        nextreg 0x07,a
        pop af
        jp leave_rom

        MACRO HOOK
        push af
        push bc
        push de
        push hl
        push ix
        ld a,PG_TAB
        ld (v_s1),a                             ; before the NEXTREG: an interrupt between puts the same page back
        nextreg 0x51,a
        ENDM
        MACRO UNHOOK
        ld hl,v_s1
        ld (hl),0xFF
        nextreg 0x51,0xFF
        call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret
        ENDM
S_HL    EQU HSTACK - 10                         ; not-address: where HOOK's pushed HL, DE stand
S_DE    EQU HSTACK - 8                          ; not-address

; ---- the drawers: C = width in bytes, B = mirrored; HL = buffer place, DE = picture ------------------------------------------
        MACRO DRAWER label, wide, mir, delta, mark
label:  HOOK
        ld hl,(S_HL)
        ld de,(S_DE)
        ld bc,mir * 256 + wide
mark:   call note
        ld a,delta
        call turbo                              ; the option: the drawer at 28 MHz
        UNHOOK
        ENDM
        DRAWER h_d2, 2, 0, D_D2, neg_d2
        DRAWER h_d2m, 2, 1, D_D2M, neg_d2m
        DRAWER h_d3, 3, 0, D_D3, neg_d3
        DRAWER h_d3m, 3, 1, D_D3M, neg_d3m
        DRAWER h_d4, 4, 0, D_D4, neg_d4
        DRAWER h_d4m, 4, 1, D_D4M, neg_d4m
; ---- the restores: DE = buffer place ---------------------------------------------------------------------------------------
        MACRO RESTORE label, wide, delta, mark
label:  HOOK
        ld de,(S_DE)
        ld c,wide * 8
mark:   call forget
        ld a,delta
        call repay                              ; always at 28 MHz: gives back the time the hooks take
        UNHOOK
        ENDM
        RESTORE h_r2, 2, D_R2, neg_r2
        RESTORE h_r3, 3, D_R3, neg_r3
        RESTORE h_r4, 4, D_R4, neg_r4
h_spike: HOOK
neg_spike: call spikes
        ld a,D_SPIKE
        UNHOOK
h_clear: HOOK
        xor a
neg_clear: ld (v_cnt),a
        inc a
        ld (v_text),a                           ; the whole buffer is filled anew: its colours too
        ld a,D_CLEAR
        UNHOOK
h_cls:  HOOK
neg_cls: call hide
        call wipe
        ld a,1
        ld (v_all),a
        ld (v_text),a
        ld a,D_CLS
        UNHOOK
h_copy: HOOK
        ld a,(v_text)                           ; cells the game wrote itself: the copy brought the floor back
        or a
        jr z,hc_t
        ld (v_all),a
        xor a
        ld (v_text),a
neg_wipe: call wipe
hc_t:   ld bc,11 * 256 + 1                      ; not-address: the tiles' eleven rows
        call ground_moved
neg_copy: call show
        ld a,D_COPY
        UNHOOK
; the parts screen brings its four rows six times running, for the time it takes: the first time the figures are shown
h_copy2: push af
        push hl
        ld hl,(v_sp)                            ; the game's stack: the way back, BC with the count in B
        inc hl
        inc hl
        inc hl
        ld a,(hl)
        cp 6                                    ; not-address: the first
        pop hl
        jr z,.first
        ld a,D_COPY2                            ; (the same way out in fetches: PUSH, POP and the CALLs)
        call hlib_r_set
        pop af
        ret
.first: pop af
        HOOK
neg_wipe2: call wipe_low
        ld bc,1 * 256 + 18                      ; not-address: rows 18-21 hold parts of three rows of tiles
        call ground_moved
        ld bc,2 * 256 + 19                      ; not-address
        call ground_moved
neg_copy2: call show
        ld a,D_COPY2
        UNHOOK
h_print: HOOK
neg_print: call cut
        ld a,D_PRINT
        UNHOOK

; the option on: A = the hook's R delta -> the delta for this way, the game's stack gets t_slow and the speed
turbo:  ld c,a
        ld a,(v_turbo)
        or a
        ld a,c
        ret z
.on:    ld hl,(v_sp)
        dec hl
        dec hl
        dec hl
        dec hl
        ld (v_sp),hl                            ; the room first: an interrupt's pushes go below SP, never over the words
        ld (hl),low t_slow
        inc hl
        ld (hl),high t_slow
        inc hl
        ld (hl),0                               ; the speed word's low byte (flags of t_slow's HL: kept by it)
        inc hl
        ld a,(v_speed)
        ld (hl),a
        ld a,3
        ld (v_speed),a                          ; leave keeps 28 MHz
        ld a,c
        sub T_SLOW_M1
        ret

repay:  ld c,a
        jp turbo + 7                            ; not-address: behind the option's question
        ASSERT turbo.on == turbo + 7

; ---- the list ---------------------------------------------------------------------------------------------------------------
; C = bytes wide, B = mirrored, HL = buffer place, DE = the picture's bytes
note:   ld a,b
        ld (v_turns),a
        push hl
        ld a,(SITE_LOCAL_VAR_STEP)              ; 1: top down; else from the last line up
        dec a
        jr z,.up
        ld a,(v_turns)
        or 2
        ld (v_turns),a
        ld a,(SITE_LOCAL_VAR_LINES)
        dec a
        ld b,a
        ld l,c
        ld h,0
.f:     ex de,hl
        and a
        sbc hl,de
        ex de,hl
        djnz .f                                 ; DE = the first line's place in the picture
.up:    ld h,d
        ld l,e
        ld a,d
        cp high SITE_LOCAL_ENEMY_SET
        jr c,.key
        ld a,d
        cp high SITE_LOCAL_ENEMY_END
        jr nc,.key
        call enemy                              ; DE = the key of the level's source
.key:   call find                               ; IX = the entry of picture DE, width C bytes; carry: none
        pop hl
        jr c,note_bad
        ld de,BUFFER
        and a
        sbc hl,de
        ld d,h
        ld e,l                                  ; DE = the place in the buffer
        ld a,(v_turns)
        ld c,a
        ld b,0
; IX = entry, DE = place, C = turns, B = kind -> appended
append: ld a,(v_cnt)
        cp MOST
        jr nc,note_bad
        ld l,a
        inc a
        ld (v_cnt),a
        ld h,0
        add hl,hl
        push de
        ld d,h
        ld e,l
        add hl,hl
        add hl,de                               ; HL = 6 * n
        ld de,list
        add hl,de
        pop de
        ld a,ixl
        ld (hl),a
        inc hl
        ld a,ixh
        ld (hl),a
        inc hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),c
        inc hl
        ld (hl),b
        ret
note_bad:
        ld a,1
        ld (v_bad),a
        ret

; DE = a place in the level's set of pre-shifted enemies, C = width -> DE = source address of the frame + the shift
enemy:  push bc
        ld hl,SITE_LOCAL_ENEMY_SET
        ex de,hl
        and a
        sbc hl,de                               ; HL = offset in the set
        ld a,c
        cp 4
        jr z,.big
        ld de,0xC0                              ; not-address: a frame of the small set
        ld b,0x20                               ; not-address: its source
        ld c,0x30                               ; not-address: a shift
        jr .f
.big:   ld de,0x180                             ; not-address: a frame of the big set
        ld b,0x48                               ; not-address
        ld c,0x60                               ; not-address
.f:     xor a                                   ; A = source offset of the frame
.l:     and a
        sbc hl,de
        jr c,.rest
        add a,b
        jr .l
.rest:  add hl,de                               ; HL = offset in the frame
        ld e,c
        ld d,0
        ld c,a                                  ; C = source offset
        ld b,0                                  ; B = shift
.s:     and a
        sbc hl,de
        jr c,.done
        inc b
        jr .s
.done:  ld hl,(SITE_LOCAL_VAR_ENEMY)
        ld a,l
        add a,c
        ld l,a
        jr nc,.n
        inc h
.n:     ld a,l
        add a,b
        ld l,a
        jr nc,.m
        inc h
.m:     ex de,hl
        pop bc
        ret

; DE = a key, C = bytes wide -> IX = its entry; carry: none. Binary search over the sorted keys.
find:   push bc
        ld b,0                                  ; B = low
        ld a,(v_count)
        ld c,a                                  ; C = behind the last
.l:     ld a,b
        cp c
        jr nc,.none
        add a,c
        rra
        push af                                 ; the middle
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        push de
        ld de,t_keys
        add hl,de
        pop de
        ld a,(hl)
        inc hl
        sub e
        ld ixl,a
        ld a,(hl)
        inc hl
        sbc a,d
        jr c,.above
        or ixl
        jr z,.hit
        pop af
        ld c,a
        jr .l
.above: pop af
        inc a
        ld b,a
        jr .l
.hit:   pop af
        ld a,(hl)
        ld ixl,a
        inc hl
        ld a,(hl)
        ld ixh,a
        pop bc
        ld a,c
        add a,a
        add a,a
        add a,a
        cp (ix+2)                               ; not-address: the entry's width
        jr nz,.wrong
        and a
        ret
.wrong: scf
        ret
.none:  pop bc
        scf
        ret

; DE = buffer place, C = width in dots: the last figure noted there goes
forget: ld hl,BUFFER
        ex de,hl
        and a
        sbc hl,de
        ex de,hl                                ; DE = the place
        ld a,(v_cnt)
.l:     or a
        ret z
        dec a
        ld b,a                                  ; B = the index
        call at_item                            ; HL = the item
        push hl
        ld a,(hl)
        ld ixl,a
        inc hl
        ld a,(hl)
        ld ixh,a
        inc hl
        ld a,(hl)
        cp e
        jr nz,.no
        inc hl
        ld a,(hl)
        cp d
        jr nz,.no
        inc hl
        inc hl
        ld a,(hl)                               ; kind: the blocks of spikes are not restored
        or a
        jr nz,.no
        ld a,(ix+2)                             ; not-address: the entry's width
        cp c
        jr z,.gone
.no:    pop hl
        ld a,b
        jr .l
.gone:  pop hl
; HL = the item of index B: out of the list
drop:   ld d,h
        ld e,l
        ld a,ITEM
        add a,l
        ld l,a
        jr nc,.n
        inc h
.n:     ld a,(v_cnt)
        dec a
        ld (v_cnt),a
        sub b
        ret z                                   ; it was the last
        ld c,a
        add a,a
        add a,c
        add a,a
        ld c,a
        ld b,0
        ldir
        ret
; A = index -> HL = the item; A kept
at_item: push de
        ld l,a
        ld h,0
        add hl,hl
        ld d,h
        ld e,l
        add hl,hl
        add hl,de
        ld de,list
        add hl,de
        pop de
        ret

; the five blocks of spikes, drawn over the items and the enemies and under the player
spikes: ld a,(v_cnt)
.d:     or a                                    ; the old ones go
        jr z,.add
        dec a
        ld b,a
        call at_item
        push hl
        ld de,5
        add hl,de
        ld a,(hl)
        pop hl
        or a
        ld a,b
        jr z,.d
        push af
        call drop
        pop af
        jr .d
.add:   ld hl,SITE_LOCAL_SPIKE_LIST
        ld b,5                                  ; not-address: the game's five
sp_a:   ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,d
        or e
        ret z
        ld a,l
        add a,7
        ld l,a
        jr nc,.n
        inc h
.n:     push hl
        push bc
        ex de,hl
        ld de,BUFFER
        and a
        sbc hl,de
        push hl
        ld ix,(v_spk)
        ld a,ixh
        or a
        jr nz,.have
        ld de,SITE_LOCAL_SPIKE_ART
        ld c,4                                  ; not-address: bytes wide
        call find
        jr c,.have
        ld (v_spk),ix
.have:  pop de
        jr c,sp_u
        ld bc,0x0100                            ; not-address: kind 1, not turned
neg_skind: call append
        jr sp_u2
sp_u:   ld a,1
        ld (v_bad),a
sp_u2:  pop bc
        pop hl
        djnz sp_a
        ret

; ---- the screen cleared: every sprite off -----------------------------------------------------------------------------------
hide:   ld a,(v_was)
        or a
        ret z
        ld b,a
        xor a
.l:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .l
        xor a
        ld (v_was),a
        ret

; ---- the printer writes a cell of the view: the sprites over it go (the next copy shows them again) -----------------------
cut:    ld a,(SITE_LOCAL_VAR_COLUMN)
        and 0x1F
        cp 24                                   ; not-address: the view's columns
        ret nc
neg_mark: call mark
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld (v_cx),hl
        ld a,(SITE_LOCAL_VAR_ROW)
        add a,a
        add a,a
        add a,a
        ld l,a
        ld (v_cy),hl
        ld a,(v_was)
.l:     or a
        ret z
        dec a
        ld c,a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,shadow
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        push hl
        ld hl,(v_cx)                            ; over in x: -16 < sprite x - cell x < 8
        ex de,hl
        and a
        sbc hl,de
        ld de,15
        add hl,de
        ld de,23
        and a
        sbc hl,de
        pop hl
        ld a,c
        jr nc,.l
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,(v_cy)
        ex de,hl
        and a
        sbc hl,de
        ld de,15
        add hl,de
        ld de,23
        and a
        sbc hl,de
        ld a,c
        jr nc,.l
        nextreg 0x34,a
        nextreg 0x38,0
        jr .l

; ---- printed cells: a bit a cell of the view, set by the printer, forgotten where the buffer is copied over it ------------------
; A = column: the cell's bit is set (A kept)
mark:   push af
        ld c,a
        ld a,1
        ld (v_all),a
        ld (v_text),a
        ld (v_fresh),a
        ld a,(SITE_LOCAL_VAR_ROW)
        cp 24                                   ; not-address: the view's rows
        jr nc,.n
        ld b,a
        add a,a
        add a,b
        ld e,a
        ld d,0
        ld hl,printed
        add hl,de
        ld a,c
.b:     cp 8                                    ; not-address: bits a byte
        jr c,.f
        sub 8                                   ; not-address
        inc hl
        jr .b
.f:     inc a
        ld b,a
        xor a
        scf
.s:     rla
        djnz .s
        or (hl)
        ld (hl),a
.n:     pop af
        ret
wipe:   ld hl,printed
        ld b,72                                 ; not-address: 24 rows of 3 bytes
.w:     ld (hl),0
        inc hl
        djnz .w
        ret
wipe_low: ld hl,printed + 18 * 3                ; not-address: the parts screen's copy brings the rows 18 to 21
        ld b,4 * 3                              ; not-address
        jr wipe.w

; a printed cell still on the screen lies over a figure's sprite: a sprite of the cell itself, as the screen shows it, in front
covers: ld a,(v_text)
        or a
        ret z                                   ; nothing printed since the last whole copy
        xor a
        ld (v_cover),a
        ld (v_row),a
        ld hl,printed
        ld a,(v_fresh)
        or a
        jr z,.f
        xor a                                   ; something was printed: no cover's picture holds any more
        ld (v_fresh),a
        ld de,kept
        ld b,COVERS
        dec a
.k:     ld (de),a
        inc de
        inc de
        inc de
        djnz .k
.f:     ld a,(v_was_n)
        or a
        ret z
.row:   ld a,(hl)
        inc hl
        or (hl)
        inc hl
        or (hl)
        dec hl
        dec hl
        jr z,.next
        push hl
        call close                              ; the sprites that reach into this row
        or a
        jr z,.none
        xor a
.col:   ld (v_col),a
        pop hl                                  ; the row's bytes (cover takes HL)
        push hl
        call cellbits                           ; A = the two cells' bits
        ld (v_two),a
        or a
        call nz,cover
        ld a,(v_col)
        add a,2
        cp 24                                   ; not-address: the view's columns
        jr c,.col
.none:  pop hl
.next:  inc hl
        inc hl
        inc hl
        ld a,(v_row)
        inc a
        ld (v_row),a
        cp 24                                   ; not-address: rows
        jr c,.row
        ret
; the figures' sprites with a line in cell row v_row -> near: their x + 32; A = how many
close:  ld a,(v_row)
        add a,a
        add a,a
        add a,a
        add a,32 - 16                           ; not-address: -16 < y - row < 8
        ld c,a
        ld a,(v_was_n)
        ld b,a
        xor a
        ld (v_near),a
        ld de,near
        ld hl,stage + 1
.l:     ld a,(hl)
        sub c
        dec a
        cp 23                                   ; not-address
        jr nc,.n
        dec hl
        ld a,(hl)
        inc hl
        ld (de),a
        inc de
        ld a,(v_near)
        inc a
        ld (v_near),a
.n:     inc hl
        inc hl
        inc hl
        inc hl
        inc hl
        djnz .l
        ld a,(v_near)
        ret
; HL = the row's three bytes, v_col = an even column -> A = its two bits
cellbits: push hl
        ld a,(v_col)
.b:     cp 8                                    ; not-address
        jr c,.f
        sub 8                                   ; not-address
        inc hl
        jr .b
.f:     ld b,a
        ld a,(hl)
        inc b
        jr .t
.s:     rrca
.t:     djnz .s
        and 3
        pop hl
        ret

cover:  ld a,(v_cover)
        cp COVERS
        ret nc
        ld a,(v_n)
        cp 128                                  ; not-address: sprites
        ret nc
        ld a,(v_col)                            ; the box: 16 x 8 at (v_cx, v_cy)
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld (v_cx),hl
        ld a,(v_row)
        add a,a
        add a,a
        add a,a
        ld l,a
        ld (v_cy),hl
        ld a,(v_cx)
        add a,32 - 16                           ; not-address: -16 < x - column < 16
        ld c,a
        ld a,(v_near)
        ld b,a
        ld hl,near
.o:     ld a,(hl)
        inc hl
        sub c
        dec a
        cp 31                                   ; not-address
        jr c,.over
        djnz .o
        ret                                     ; no figure under these cells
.over:  ld a,(v_cover)
        add a,PLACES
        ld (v_place),a
; the same cells as in this cover's picture: it is there
        ld a,(v_cover)
        ld e,a
        add a,a
        add a,e
        ld e,a
        ld d,0
        ld hl,kept
        add hl,de
        ld c,0
        ld a,(v_row)
        call same
        ld a,(v_col)
        call same
        ld a,(v_two)
        call same
        ld a,c
        or a
        jr z,c_show
; the pattern: the two cells from the screen, into the place behind both halves
        ld a,(v_place)
        rrca
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,(v_row)                            ; the screen's line: 0x4000 + third, row, column
        and 0x18
        or 0x40                                 ; not-address: the screen
        ld d,a
        ld a,(v_row)
        and 7
        rrca
        rrca
        rrca
        ld hl,v_col
        or (hl)
        ld e,a                                  ; DE = the left cell's top line
        ld a,(v_row)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(v_col)
        add a,l
        ld l,a
        ld a,h
        add a,0x58                              ; not-address: the screen's colours
        ld h,a                                  ; HL = its colour byte
        ld b,8                                  ; not-address: lines
.line:  push bc
        push de
        push hl
        ld a,(v_two)
        and 1
        call bytes4
        pop hl
        inc hl
        inc e
        push hl
        ld a,(v_two)
        and 2
        call bytes4
        pop hl
        dec hl
        pop de
        pop bc
        inc d
        djnz .line
        ld b,64                                 ; not-address: the eight lines below: see-through
        xor a
        ld c,0x5B                               ; not-address: the pattern port
.z:     out (c),a
        djnz .z
c_show: ld c,PAL_COVER
        call stand
        ld a,(v_cover)
        inc a
        ld (v_cover),a
        ret
; (HL) = A, HL one on; C becomes 1 when it was another
same:   cp (hl)
        jr z,.s
        ld (hl),a
        ld c,1
.s:     inc hl
        ret
; A = the cell is printed, (DE) = its pixel line, (HL) = its colour byte -> four pattern bytes (0: see-through)
bytes4: or a
        jr nz,.p
        ld bc,0x005B                            ; not-address: the pattern port
        out (c),a
        out (c),a
        out (c),a
        out (c),a
        ret
.p:     ld a,(hl)                               ; ink and paper as palette places (the black of place 0 is place 8)
        and 7
        bit 6,(hl)
        jr z,.i
        or 8
.i:     or a
        jr nz,.i2
        ld a,8                                  ; not-address
.i2:    ld c,a                                  ; C = ink
        ld a,(hl)
        rrca
        rrca
        rrca
        and 7
        bit 6,(hl)
        jr z,.q
        or 8
.q:     or a
        jr nz,.q2
        ld a,8                                  ; not-address
.q2:    ld (v_attr),a                           ; paper
        ld a,(de)
        ld l,a                                  ; L = the pixels (HL is put back by the caller)
        ld h,4                                  ; not-address: two dots a byte
.d:     sla l
        ld a,c
        jr c,.a
        ld a,(v_attr)
.a:     add a,a
        add a,a
        add a,a
        add a,a
        ld b,a
        sla l
        ld a,c
        jr c,.b
        ld a,(v_attr)
.b:     or b
        push bc
        ld bc,0x005B                            ; not-address: the pattern port
        out (c),a
        pop bc
        dec h
        jr nz,.d
        ret

; ---- the noted figures -> sprites, in the order they were noted (the later in front) ---------------------------------------
; First every sprite's five bytes are made (stage) and the pictures they need are loaded to places no sprite shows; then the
; bytes go to the sprites in one go. A figure that stands as it stood at the last picture, over the same ground, keeps its bytes.
show:   ld a,(v_all)
        or a
        call nz,areas
        ld hl,v_show
        inc (hl)
        call z,age
        xor a
        ld (v_n),a
s_em:   ld (v_at),a
        ld hl,v_cnt
        cp (hl)
        jr nc,s_done
        call item                               ; HL = the item, IX = its entry
        ld a,(v_at)
        ld e,a
        ld d,0
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld bc,t_last
        add hl,bc                               ; HL = the note of the last picture, DE = the item
        push hl
        ld a,(v_all)
        or a
neg_keep: jr nz,s_new
        ld a,(v_at)
        ld bc,v_last
        push hl
        ld h,b
        ld l,c
        cp (hl)
        pop hl
        jr nc,s_new
        push de
        ld b,ITEM
.c:     ld a,(de)
        cp (hl)
        jr nz,s_other
        inc hl
        inc de
        djnz .c
        ld a,(v_n)
        cp (hl)
        jr nz,s_other                           ; its sprites have other numbers now
        inc hl
        ld a,(hl)
        or a
        jr z,s_other
        ld b,a                                  ; its sprites
        ld a,(v_n)
        pop de
        pop hl
        ld e,a
        add a,b
        ld (v_n),a
        ld d,high t_of
        set 7,e                                 ; not-address: t_of's low half
        ld a,(v_show)
        ld c,a
        ld h,high t_stamp
.p:     ld a,(de)                               ; their pictures are in use
        ld l,a
        ld (hl),c
        inc e
        djnz .p
        jr s_next
s_other: pop de
s_new:  pop hl
        push hl
        ex de,hl
        push hl
        ld bc,ITEM
        ldir
        ld a,(v_n)
        ld (de),a
        pop hl
        call one
        pop hl
        ld de,ITEM
        add hl,de
        ld a,(v_n)
        sub (hl)
        inc hl
        ld (hl),a
s_next: ld a,(v_at)
        inc a
        jp s_em
s_done: ld a,(v_cnt)
        ld (v_last),a
        xor a
        ld (v_all),a
        ld a,(v_n)
        ld (v_was_n),a
neg_covers: call covers
        ld a,(v_n)
        or a
        jr z,s_out
        ld e,a
        xor a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,0x57                               ; not-address: the attribute port
        ld hl,stage
.b:     outi
        outi
        outi
        outi
        outi
        dec e
        jr nz,.b
s_out:  ld a,(v_was)
        ld hl,v_n
        sub (hl)
        jr c,c_kept
        jr z,c_kept
        ld b,a
        ld a,(hl)
neg_off:
c_clr:  nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz c_clr
c_kept: ld a,(v_n)
        ld (v_was),a
        ret

; The game colours the floor by tiles of 2 x 2 cells (0x8B63, the spikes 0x89EC) at odd rows and columns; all else is filled with
; the buffer (the clear). B rows of tiles, every second row from C: a cell of each tile against the last picture -> v_all set
; where one changed.
ground_moved: ld a,c
        call line_of
        inc l
        ld a,c
        dec a
        and 0x1E                                ; not-address
        add a,a
        add a,a
        add a,a
        ld e,a
        ld d,high t_known
.row:
        REPT 11                                 ; not-address: tiles
        ld a,(de)
        cp (hl)
        call nz,gm_other
        inc l
        inc l
        inc e
        ENDR
        ld a,l
        add a,64 - 22                           ; not-address
        ld l,a
        jr nc,.n
        inc h
.n:     ld a,e
        add a,16 - 11                           ; not-address
        ld e,a
        dec b
        jp nz,.row
        ret
gm_other: ld a,(hl)
        ld (de),a
neg_moved: ld a,1
        ld (v_all),a
        ret
; A = a row -> HL = its first colour on the screen
line_of: rrca
        rrca
        rrca
        ld h,a
        and 0xE0
        ld l,a
        ld a,h
        and 3
        or high SCREEN_COLOURS
        ld h,a
        ret

; t_area: for each cell of the view what the 3 x 3 cells from it to the right and down show: 1 floor, 2 black space, 3 both;
; cells outside the view do not count
areas:  ld hl,SCREEN_COLOURS
        ld de,t_area
.row:   push hl                                 ; first each cell with the two to its right
        ld a,l
        add a,23                                ; not-address: from the last column back
        ld l,a
        ld e,a
        ld bc,0                                 ; B, C = the two to the right
        ld a,24                                 ; not-address
.c:     push af
        ld a,(hl)
        and 0x38                                ; not-address: the paper
        ld a,1
        jr nz,.f
        inc a
.f:     push af
        or b
        or c
        ld (de),a
        ld c,b
        pop af
        ld b,a
        dec l
        dec e
        pop af
        dec a
        jr nz,.c
        pop hl
        ld a,l
        add a,32                                ; not-address: a row
        ld l,a
        jr nc,.n
        inc h
        inc d
.n:     ld a,h
        cp high SCREEN_COLOURS + 3
        jr c,.row
        ld hl,t_area                            ; then each row with the two below
        ld de,t_area + 32                       ; not-address
.r:     ld a,h                                  ; HL = the row, DE = the one below
        ld b,d
        ld a,e
        add a,32                                ; not-address
        ld c,a
        jr nc,.m
        inc b                                   ; BC = the second below
.m:     push hl
        push de
        ld a,24                                 ; not-address: columns
.d:     push af
        ld a,(bc)
        ex de,hl
        or (hl)
        ex de,hl
        or (hl)
        ld (hl),a
        inc l
        inc e
        inc c
        pop af
        dec a
        jr nz,.d
        pop hl
        pop de                                  ; the next row and the one below it
        ex de,hl
        ld a,l
        add a,32
        ld l,a
        ld a,h
        adc a,0
        ld h,a
        ld a,e
        add a,32
        ld e,a
        ld a,d
        adc a,0
        ld d,a
        ld a,h
        cp high t_area + 2
        jr c,.r
        ld a,l
        cp 0xC0                                 ; not-address: rows 22 and 23 have fewer below
        jr c,.r
        jr nz,.last
        ld b,24                                 ; not-address
.e:     ld a,(de)                               ; row 22 with row 23
        or (hl)
        ld (hl),a
        inc l
        inc e
        djnz .e
.last:  ret

; the pictures' numbers begin again: those of the last one stay known, the others are old
age:    ld hl,t_stamp
        ld b,PLACES
.a:     ld a,(hl)
        inc a
        ld (hl),0
        jr nz,.b
        ld (hl),1
.b:     inc l
        djnz .a
        ld a,2
        ld (v_show),a
        ret

; A = index -> HL = the item, IX = its entry
item:   call at_item
        ld a,(hl)
        ld ixl,a
        inc hl
        ld a,(hl)
        ld ixh,a
        dec hl
        ret

; IX = the entry, HL = the item: its sprites, and again where the ring buffer takes it on
one:    inc hl
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = place in the buffer
        inc hl
        ld a,(hl)
        ld (v_turns),a
        ex de,hl                                ; HL = place -> line (v_by) and column
        ld bc,0
        ld de,768                               ; not-address: 32 lines
.a:     and a
        sbc hl,de
        jr c,.a1
        ld a,c
        add a,32
        ld c,a
        jr .a
.a1:    add hl,de
        ld de,96                                ; not-address: 4 lines
.b:     and a
        sbc hl,de
        jr c,.b1
        ld a,c
        add a,4
        ld c,a
        jr .b
.b1:    add hl,de
        ld a,l                                  ; 0-95
.d:     sub 24                                  ; not-address: bytes a line
        jr c,.d1
        inc c
        jr .d
.d1:    add a,24                                ; not-address
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld (v_bx),hl                            ; x = column * 8
        ld l,c
        ld (v_by),hl
        ld a,(ix+2)
        sub 16                                  ; not-address: a sprite's dots
        ld l,a
        sbc a,a
        ld h,a
        ld (v_wide),hl                          ; width - 16
        ld a,(ix+8)                             ; not-address: lines
        sub 16                                  ; not-address
        ld l,a
        sbc a,a
        ld h,a
        ld (v_high),hl                          ; lines - 16
        ld l,(ix+6)
        ld h,(ix+7)
        ld (v_pc),hl
        ld hl,(v_bx)
        ld (v_x),hl
        ld hl,(v_by)
        ld (v_y),hl
        call emit
        ld a,(v_bx)                             ; past the right edge: at the left, one line lower
        add a,(ix+2)
        jr c,.right
        cp 193                                  ; not-address: the view's width + 1
        jr c,on_bottom
.right: ld hl,(v_bx)
        ld de,-192                              ; not-address
        add hl,de
        ld (v_x),hl
        ld hl,(v_by)
        inc hl
        ld (v_y),hl
neg_wrap: call emit
on_bottom: ld a,(v_by)                            ; past the last line: at the top
        add a,(ix+8)
        jr c,on_down
        cp 193                                  ; not-address: the view's lines
        ret c
on_down:  ld hl,(v_bx)
        ld (v_x),hl
        ld hl,(v_by)
        ld de,-192                              ; not-address
        add hl,de
        ld (v_y),hl
neg_under: call emit
        ld a,(v_bx)
        add a,(ix+2)
        jr c,on_both
        cp 193                                  ; not-address
        ret c
on_both:  ld hl,(v_x)
        ld de,-192                              ; not-address
        add hl,de
        ld (v_x),hl
        ld hl,(v_y)
        inc hl
        ld (v_y),hl
        jp emit
; the pieces of the figure at (v_x, v_y)
emit:   ld a,(ix+1)                             ; the kind's palette block
        ld (v_pal),a
        ld l,(ix+4)
        ld h,(ix+5)
        ld (v_pat),hl
        ld a,(ix+0)
        ld (v_left),a
        ld hl,(v_pc)
o_piece: ld a,(v_n)
        cp 128                                  ; not-address: sprites
        ret nc
        ld a,(hl)                               ; dx, signed
        inc hl
        ld e,a
        rla
        sbc a,a
        ld d,a
        ld a,(v_turns)
        and 1
        jr z,o_px
        push hl
        ld hl,(v_wide)
        and a
neg_mirx: sbc hl,de
        ex de,hl
        pop hl
o_px:   push hl
        ld hl,(v_x)
        add hl,de
        ld (v_cx),hl                            ; the sprite's left dot on the screen
        pop hl
        ld a,(hl)                               ; dy, signed
        inc hl
        ld e,a
        rla
        sbc a,a
        ld d,a
        ld a,(v_turns)
        and 2
        jr z,o_py
        push hl
        ld hl,(v_high)
        and a
neg_flip: sbc hl,de
        ex de,hl
        pop hl
o_py:   push hl
        ld hl,(v_y)
        add hl,de
        ld (v_cy),hl
        call ground
        call loaded
        ld (v_place),a
        ld e,a
        ld a,(v_n)                              ; the place is in use, by this sprite
        or 0x80                                 ; not-address: t_of's low half
        ld l,a
        ld h,high t_of
        ld (hl),e
        ld h,high t_stamp
        ld l,e
        ld a,(v_show)
        ld (hl),a
        ld a,(v_turns)
        ld b,a
        and 1
        rlca
        rlca
        rlca
        ld c,a                                  ; bit 3: mirrored in x
        ld a,b
        and 2
        add a,a                                 ; bit 2: mirrored in y
        or c
        ld c,a
        ld a,(v_pal)
        or c
        ld c,a
        call stand
        ld hl,(v_pat)
        inc hl
        ld (v_pat),hl
        pop hl
        ld a,(v_left)
        dec a
        ld (v_left),a
        jp nz,o_piece
        ret

; one more sprite: C = palette block and mirrors, v_place its pattern, at (v_cx, v_cy)
stand:  ld a,(v_n)
        ld l,a
        ld h,0
        inc a
        ld (v_n),a
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        push hl
        add hl,de
        ld de,stage
        add hl,de                               ; HL = its five bytes
        push hl
        ld hl,(v_cx)
        ld de,32                                ; not-address: the sprites' origin
        add hl,de
        ld a,h
        and 1
        or c
        ld c,a                                  ; the third byte: with x's ninth bit
        ld b,l
        ld hl,(v_cy)
        ld de,32                                ; not-address
neg_y:  add hl,de
        ex de,hl                                ; DE = y
        pop hl
        ld (hl),b
        inc hl
        ld (hl),e
        inc hl
        ld (hl),c
        inc hl
        ld a,(v_place)
        ld c,a
        srl a
        or 0xC0                                 ; on show, five bytes
        ld (hl),a
        inc hl
        ld a,c
        rrca
        rrca
        and 0x40                                ; the half
        or 0x80                                 ; four bits a dot
        ld c,a
        ld a,d
        and 1
        or c
        ld (hl),a
        pop hl                                  ; its place for the printer
        ld de,shadow
        add hl,de
        ld de,(v_cx)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld de,(v_cy)
        ld (hl),e
        inc hl
        ld (hl),d
        ret

; the cells under the 16 x 16 dots at (v_cx, v_cy), from the screen's colours: black paper is space, any other floor, a cell
; outside the view neither -> bands, v_fl
ground: ld de,(v_cx)
        ld a,e
        and 7
        ld (v_dx),a
        ld hl,64                                ; not-address: signed eighths
        add hl,de
        srl h
        rr l
        srl l
        srl l
        ld a,l
neg_cell: sub 8                                 ; not-address
        ld c,a                                  ; C = the first column
        ld de,(v_cy)
        ld a,e
        and 7
        ld (v_dy),a
        ld hl,64                                ; not-address
        add hl,de
        srl h
        rr l
        srl l
        srl l
        ld a,l
neg_row: sub 8                                  ; not-address
        ld b,a                                  ; B = the row
        cp 24                                   ; not-address: the view's rows
        jr nc,g_full
        rrca
        rrca
        rrca
        ld h,a
        and 0xE0
        ld l,a
        ld a,c
        cp 24                                   ; not-address: and columns
        jr nc,g_full
        add a,l
        ld l,a
        ld a,h
        and 3
        add a,high t_area
        ld h,a
        ld a,(hl)
        cp 3                                    ; not-address: both kinds: which cells, then
        ld (v_fl),a
        ret nz
g_full:
        ld de,bands
        xor a
        ld (v_fl),a
g_row:   ld a,(v_dy)                             ; dots at a cell's edge: the third row, column lie outside the piece
        or a
        jr nz,g_r3
        ld a,e
        cp low (bands + 2)
        ret z
g_r3:   push bc
        push de
        ld d,0                                  ; the row's bits
        ld a,b
        cp 24                                   ; not-address: the view's rows
        jr nc,.out
        ld l,a
        and 0x18
        rrca
        rrca
        rrca
        or high SCREEN_COLOURS
        ld h,a
        ld a,l
        rrca
        rrca
        rrca
        and 0xE0
        ld l,a                                  ; HL = the row's first colour
        ld e,3                                  ; cells
        ld a,(v_dx)
        or a
        jr nz,.cell
        dec e
.cell:  sla d
        ld a,c
        cp 24                                   ; not-address: the view's columns
        jr nc,.on
        push hl
        add a,l
        ld l,a
        ld a,(hl)
        and 0x38                                ; not-address: the paper
        ld hl,v_fl
        jr z,.space
        set 0,(hl)
        jr .got
.space: set 1,(hl)
        inc d
.got:   pop hl
.on:    inc c
        dec e
        jr nz,.cell
        ld a,(v_dx)
        or a
        jr nz,.out
        ld a,d                                  ; two cells: the third as the second
        rrca
        ld a,d
        rla
        ld d,a
.out:   ld a,d
        pop de
        ld (de),a
        inc de
        pop bc
        inc b
        ld a,e
        cp low (bands + 3)
        jr nz,g_row
        ret

; the piece's pattern as its ground asks for -> A = its place
loaded: ld a,(v_fl)
        cp 3                                    ; not-address: floor and space
neg_mix: jp z,made
        ld hl,(v_pat)
        add hl,hl
        ld de,t_places
        add hl,de
        ld b,high t_floor
neg_one: and 2                                  ; not-address: space
        jr z,.at
        inc hl
        ld b,(ix+3)
.at:    ld a,(hl)                               ; the place it had: does that still hold it?
        call note_of                            ; DE = the place's note
        ld a,(de)
        cp l
        jr nz,.load
        inc e
        ld a,(de)
        cp h
        jr nz,.load
        inc e
        ld a,(de)
        inc a
        ld a,(hl)
        ret z
.load:  call room
        ld (hl),a
        call note_of
        ex de,hl
        ld (hl),e
        inc l
        ld (hl),d
        inc l
        ld (hl),0xFF                            ; not a piece made for two grounds
        ld c,a
        push bc
        call source
        pop bc
        push bc
        ld h,b
        ld b,16                                 ; not-address: lines
        call whole
        call lists
        pop bc
        ld a,c
        ret

; A = a place -> DE = its note; A, HL, BC kept
note_of: push hl
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,t_slot
        add hl,de
        ex de,hl
        pop hl
        ret

; a piece over floor and space: each dot by the cell it stands in -> A = its place. A piece that has not moved over cells that
; have not changed is found again by its note.
made:   ld a,(v_dy)
        or a
        jr nz,.k
        ld (bands + 2),a                        ; no third row of cells
.k:     add a,a
        add a,a
        add a,a
        ld hl,v_dx
        or (hl)
        ld b,a                                  ; B = where its dots begin in their cells
        ld a,(bands + 1)
        add a,a
        add a,a
        add a,a
        ld hl,bands
        or (hl)
        ld c,a                                  ; C = two rows of cells
        ld a,(v_turns)
        rrca
        rrca
        rrca
        rrca
        ld de,(v_pat)
        or d
        ld d,a                                  ; DE = the pattern and how it is turned
        ld a,e
        add a,b
        rlca
neg_hash: xor c
        add a,d
        ld l,a
        ld h,high t_hash
        push hl
        ld a,(hl)
        ex de,hl
        call note_of
        ex de,hl                                ; HL = the note, DE = the key
        ld a,(hl)
        cp e
        jr nz,m_new
        inc hl
        ld a,(hl)
        cp d
        jr nz,m_new
        inc hl
        ld a,(hl)
        cp b
        jr nz,m_new
        inc hl
        ld a,(hl)
neg_memo: cp c
        jr nz,m_new
        inc hl
        ld a,(bands + 2)
        cp (hl)
        jr nz,m_new
        pop hl
        ld a,(hl)
        ret
m_new:  pop hl
        call room
        ld (hl),a
        ex de,hl
        call note_of
        ex de,hl
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld (hl),b
        inc hl
        ld (hl),c
        inc hl
        ld c,a
        ld a,(bands + 2)
        ld (hl),a
        ld a,c
        push af
        ld a,(ix+3)
        ld (v_over),a
neg_masks: call ground_masks
        pop af
        push af
        push ix
        call source
        ld a,(v_dy)
        ld b,a                                  ; the lines the third row of cells has
        ld a,(v_turns)
        and 2                                   ; not-address: upside down
neg_mflip: jr nz,.up
        ld a,8                                  ; not-address
        sub b
        ld b,a
        ld c,0
        call some
        ld bc,0x0801                            ; not-address: eight lines of row 1
        call some
        ld a,(v_dy)
        ld b,a
        ld c,2                                  ; not-address: row 2
        call some
        jr .end
.up:    ld c,2                                  ; not-address: row 2
        call some
        ld bc,0x0801                            ; not-address: eight lines of row 1
        call some
        ld a,(v_dy)
        ld b,a
        ld a,8                                  ; not-address
        sub b
        ld b,a
        ld c,0
        call some
.end:   call lists
        pop ix
        pop af
        ret

; B lines of the pattern at DE that stand in row C of the piece's cells
some:   ld a,b
        or a
        ret z
        ld hl,bands
        ld a,l
        add a,c
        ld l,a
        jr nc,.n
        inc h
.n:     ld a,(hl)
        or a
        ld h,high t_floor
        jp z,whole
        cp 7                                    ; not-address: all three cells
        ld a,(v_over)
        ld h,a
        jp z,whole
        push hl
        ld a,c
        add a,a
        add a,a
        add a,a
        ld c,a
        push bc
        ld b,0
        ld ix,masks
        add ix,bc
        pop bc
        pop hl
        ld c,h
.l:
.k = 0
        REPT 8                                  ; not-address: bytes a line
        ld a,(de)
        inc e
        ld l,a
        ld h,high t_floor
        ld a,(hl)
        ld h,c
        xor (hl)
        and (ix+.k)
        ld h,high t_floor
        xor (hl)
        out (0x5B),a                            ; not-address: the pattern port
.k = .k + 1
        ENDR
        dec b
        jp nz,.l
        ret
; B lines at DE through the table H
whole:
        REPT 8                                  ; not-address: bytes a line
        ld a,(de)
        inc e
        ld l,a
        ld a,(hl)
        out (0x5B),a                            ; not-address: the pattern port
        ENDR
        djnz whole
        ret

; bands -> masks: for each row of cells the eight bytes that tell a pattern line's dots over space, as the sprite's mirror shows them
ground_masks: ld hl,masks
        ld de,bands
        ld b,3                                  ; not-address: rows
gm_row:  push bc
        ld a,(de)
        inc de
        push de
        rrca
        ld b,a
        sbc a,a
        ld c,a
        ld a,b
        rrca
        ld b,a
        sbc a,a
        ld e,a
        ld a,b
        rrca
        sbc a,a
        ld d,a                                  ; D, E, C = the three cells' dots
        ld a,(v_dx)
        or a
        jr z,.s0
        ld b,a
.s:     sla c
        rl e
        rl d
        djnz .s
.s0:    ld b,8                                  ; not-address: bytes a line; DE = the sixteen dots, left to right
        ld a,(v_turns)
        and 1
neg_mmir: jr nz,.m
.n:     sla e
        rl d
        sbc a,a
        and 0xF0
        ld c,a
        sla e
        rl d
        sbc a,a
        and 0x0F
        or c
        ld (hl),a
        inc hl
        djnz .n
        jr gm_next
.m:     srl d
        rr e
        sbc a,a
        and 0xF0
        ld c,a
        srl d
        rr e
        sbc a,a
        and 0x0F
        or c
        ld (hl),a
        inc hl
        djnz .m
gm_next:  pop de
        pop bc
        djnz gm_row
        ret

; -> A = a place that neither this picture nor the last one (still on show) uses; BC, DE, HL kept
room:   push hl
        push de
        push bc
        ld a,(v_show)
        ld c,a
        dec a
        ld b,a
        ld a,(v_hand)
        ld l,a
        ld h,high t_stamp
        ld e,PLACES
r_try:  inc l
        ld a,l
        cp PLACES
        jr c,.k
        ld l,0
.k:     ld a,(hl)
        cp c
        jr z,r_next
        cp b
neg_room: jr nz,r_free
r_next: dec e
        jr nz,r_try
        ld a,1
        ld (v_bad),a
r_free:  ld (hl),c
        ld a,l
        ld (v_hand),a
        pop bc
        pop de
        pop hl
        ret
; A = a place: the port stands there; DE = the bytes of pattern v_pat, its page in slot 1
source: rrca                                    ; the pattern's number, its half in bit 7
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld de,(v_pat)
        ld a,e
        and 0x3F                                ; not-address: of 64 in a page
        ld h,a
        ld l,0
        srl h
        rr l
        set 5,h                                 ; not-address: SLOT1
        ld a,e
        rlca
        rlca
        and 3
        sla d
        sla d
        or d
        add a,PG_PAT
        ex de,hl
        jr to_slot1
lists:  ld a,PG_TAB
to_slot1: ld (v_s1),a                           ; before the NEXTREG: an interrupt between puts the same page back
        nextreg 0x51,a
        ret

v_count: db 0                                   ; pictures: stored by the build
        ds 96                                   ; not-address: the stack
HSTACK:
shadow: ds 4 * 128                              ; not-address: x, y of every sprite on show
stage:  ds 5 * 128                              ; not-address: the five bytes of every sprite, until all are ready
near:   ds 128                                  ; not-address: x + 32 of the sprites near a printed row
kept:   ds 3 * COVERS                           ; row, column, cells of each cover's picture
list:   ds ITEM * MOST
v_was_n: db 0
printed: ds 72                                  ; not-address: 24 rows of 3 bytes
bands:  ds 3                                    ; the piece's cells, a byte a row: bits 2-0 left to right, 1 = black space
masks:  ds 3 * 8                                ; not-address: for each row of cells a pattern line's eight bytes: F = a dot over space
; a pattern byte (two dots) as it shows: over floor; a figure over space; lines alone over space. Stored by the build.
        ALIGN 256                               ; not-address
t_floor: ds 256                                 ; not-address
t_space: ds 256                                 ; not-address
t_lines: ds 256                                 ; not-address
code_end:
        ASSERT code_end <= SLOT1

; =============================== the start-up, called once by the loader stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,entries
        ld b,0                                  ; all 256
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128                                  ; not-address: sprites
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,0
        nextreg 0x19,191                        ; the view: 24 columns, 192 lines
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x15,0x01                       ; sprites on, the later one in front
        ret
setup_end:
entries EQU setup_end                           ; 256 bytes behind the code: stored by the build

        SAVEBIN "motos_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "motos_code.bin",code,code_end-code
        SAVEBIN "motos_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

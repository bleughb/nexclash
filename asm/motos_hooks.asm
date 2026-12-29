; Motos (Mastertronic Added Dimension, 128K tape, played in 48K mode): every figure as a hardware sprite over the game's own screen.
; Engine nexclash/motos.py, facts games/motos.md; game addresses are SITE_* names (docs/sites/motos.json).
; The game ORs its figures into a ring buffer (24 bytes x 192 lines), copies it to the screen and writes back what each
; figure covered. Here the drawers run as they did but for their stores (NOP): the buffer holds no figure. Hooks note the
; figures at the drawers, forget them at the restores, and show the noted ones as sprites behind the copy.
; Entries: free bytes of the 48K ROM (the build's own alt ROM image). The rest: a page at slot 0 with its own stack and its
; own IM 2 table. No hook holds interrupts off.
; "Busy-screen slowdown fix" (v_turbo, off by default): a drawer or restore runs at 28 MHz and gives the speed back behind it.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_PAT  EQU 28                                  ; not-address: the pictures' patterns, 64 a page, at slot 1
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
I_GAME  EQU 0xBE                                ; not-address: the game's I
I_HOOK  EQU 0x01                                ; not-address: I while the hooks' page is mapped
MOST    EQU 42                                  ; not-address: figures the list holds
ITEM    EQU 6                                   ; not-address: entry(2), place(2), turns(1), kind(1)
HALF    EQU 56                                  ; not-address: pattern places of one half
COVERS  EQU 16                                  ; not-address: the places behind both halves: printed cells over figures
PAL_EFFECT EQU 6 * 16                           ; not-address: the palette blocks of the effects, of them over black space,
PAL_SPACE EQU 7 * 16                            ; not-address
PAL_COVER EQU 8 * 16                            ; not-address: and of the screen's own sixteen colours
BUFFER  EQU SITE_LOCAL_BUFFER
BUFLEN  EQU 24 * 192                            ; not-address
        INCLUDE "lib/hlib_speed.asm"

; what the original's R gets from a site to where the game goes on, less the hook's fetches (measured by the verify)
D_D2  EQU 104 ; not-address: R
D_D2M  EQU 104 ; not-address: R
D_D3  EQU 104 ; not-address: R
D_D3M  EQU 104 ; not-address: R
D_D4  EQU 104 ; not-address: R
D_D4M  EQU 104 ; not-address: R
D_R2  EQU 104 ; not-address: R
D_R3  EQU 104 ; not-address: R
D_R4  EQU 104 ; not-address: R
D_SPIKE  EQU 104 ; not-address: R
D_CLEAR  EQU 104 ; not-address: R
D_CLS  EQU 104 ; not-address: R
D_COPY  EQU 102 ; not-address: R
D_COPY2 EQU 104 ; not-address: R
D_PRINT  EQU 104 ; not-address: R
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
        jp SITE_LOCAL_DRAW_TWO_MIRRORED + 5
t_d3:   STUB h_d3
        exx
        ld a,(SITE_LOCAL_VAR_LINES)
        jp SITE_LOCAL_DRAW_THREE + 4
t_d3m:  STUB h_d3m
        inc hl
        inc hl
        exx
        ld a,(SITE_LOCAL_VAR_LINES)
        jp SITE_LOCAL_DRAW_THREE_MIRRORED + 6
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
        jp SITE_LOCAL_DRAW_FOUR_MIRRORED + 7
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
t_copy2: call SITE_LOCAL_COPY_PART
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
v_fill: db 0
v_half: db 0
v_try:  db 0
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
v_first: db 0
v_pc:   dw 0                                    ; the pieces' list
v_cx:   dw 0
v_cy:   dw 0
v_bad:  db 0                                    ; draws of an unlisted picture, or no room in the list
v_cover: db 0                                   ; printed cells covered in this picture
v_row:  db 0
v_col:  db 0
v_two:  db 0                                    ; which of the two cells are printed
v_attr: db 0
v_pics: dw 0                                    ; the entries: stored by the build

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

; the way in, shared: I on this page's table, R kept, the hooks' own stack. The caller's registers are untouched.
enter2: push af
        ld a,I_HOOK
        ld i,a
        pop af
        HLIB_R_IN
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
        pop af
        jp leave_rom

        MACRO HOOK
        push af
        push bc
        push de
        push hl
        push ix
        HLIB_SPEED_IN v_speed
        ld a,1
        ld (v_fast),a
        ENDM
        MACRO UNHOOK
        call hlib_r_set
        xor a
        ld (v_fast),a
        HLIB_SPEED_OUT v_speed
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
        call turbo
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
        ld a,D_CLEAR
        UNHOOK
h_cls:  HOOK
neg_cls: call hide
        call wipe
        ld a,D_CLS
        UNHOOK
h_copy: HOOK
neg_wipe: call wipe
neg_copy: call show
        ld a,D_COPY
        UNHOOK
h_copy2: HOOK
neg_wipe2: call wipe_low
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
        ld hl,(v_sp)
        dec hl
        dec hl
        ld a,(v_speed)
        ld (hl),0                               ; the word's low byte (flags of t_slow's HL: kept by it)
        ld d,a
        inc hl
        ld (hl),d
        dec hl
        dec hl
        ld (hl),high t_slow
        dec hl
        ld (hl),low t_slow
        ld (v_sp),hl
        ld a,3
        ld (v_speed),a                          ; UNHOOK leaves 28 MHz
        ld a,c
        sub T_SLOW_M1
        ret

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
        ld de,SITE_LOCAL_SPIKE_ART
        ld c,4                                  ; not-address: bytes wide
        call find
        pop de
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
covers: xor a
        ld (v_cover),a
        ld (v_row),a
        ld hl,printed
.row:   ld a,(hl)
        inc hl
        or (hl)
        inc hl
        or (hl)
        dec hl
        dec hl
        jr z,.next
        push hl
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
        pop hl
.next:  inc hl
        inc hl
        inc hl
        ld a,(v_row)
        inc a
        ld (v_row),a
        cp 24                                   ; not-address: rows
        jr c,.row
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
        ld a,(v_was_n)                          ; the figures' sprites
.o:     or a
        ret z                                   ; no figure under these cells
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
        ld hl,(v_cx)
        ex de,hl
        and a
        sbc hl,de
        ld de,15                                ; not-address: -16 < sprite - box < 16
        add hl,de
        ld de,31                                ; not-address
        and a
        sbc hl,de
        pop hl
        ld a,c
        jr nc,.o
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,(v_cy)
        ex de,hl
        and a
        sbc hl,de
        ld de,15                                ; not-address: -16 < sprite - box < 8
        add hl,de
        ld de,23                                ; not-address
        and a
        sbc hl,de
        ld a,c
        jr nc,.o
; the pattern: the two cells from the screen, into the place behind both halves
        ld a,(v_cover)
        add a,2 * HALF
        ld (v_place),a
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
        ld a,(v_n)
        nextreg 0x34,a
        inc a
        ld (v_n),a
        ld hl,(v_cx)
        ld de,32                                ; not-address: the sprites' origin
        add hl,de
        ld a,l
        nextreg 0x35,a
        ld a,h
        and 1
        ld c,a
        ld hl,(v_cy)
        add hl,de
        ld a,l
        nextreg 0x36,a
        ld a,PAL_COVER
        or c
        nextreg 0x37,a
        ld a,(v_place)
        srl a
        or 0xC0
        nextreg 0x38,a
        ld a,(v_place)
        rrca
        rrca
        and 0x40
        or 0x80
        nextreg 0x39,a
        ld a,(v_n)                              ; its place for the printer, as a figure's sprite
        dec a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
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
        ld a,(v_cover)
        inc a
        ld (v_cover),a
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
show:   ld a,3
        ld (v_try),a
s_again: xor a
s_up:   ld (v_at),a
        ld hl,v_cnt
        cp (hl)
        jr nc,s_emit
        call item                               ; IX = its entry
        ld a,(ix+3)                             ; not-address: a field of the entry
        inc a
        jr nz,s_un
        ld a,(v_fill)
        add a,(ix+0)
        cp HALF + 1
        jr c,s_fits
        call flush
        ld hl,v_try
        dec (hl)
        jr nz,s_again
        jr s_emit
s_fits: call upload
s_un:   ld a,(v_at)
        inc a
        jr s_up
s_emit: xor a
        ld (v_n),a
s_em:   ld (v_at),a
        ld hl,v_cnt
        cp (hl)
        jr nc,s_done
        call item
        ld a,(ix+3)                             ; not-address: a field of the entry
        inc a
        call nz,one
s_next: ld a,(v_at)
        inc a
        jr s_em
s_done: ld a,(v_n)
        ld (v_was_n),a
neg_covers: call covers
        ld a,(v_was)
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
        ld a,(ix+3)                             ; not-address: a field of the entry
        ld (v_first),a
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
; an effect's lines take the ink the game shows them in: over black space (paper 0 under the middle of this copy of it) the white
; block
space:  ld a,(ix+8)                             ; not-address: lines
        srl a
        ld hl,(v_y)
        call middle                             ; A = the line in the view
        and 0xF8
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,de
        add hl,de                               ; HL = 24 * the row
        push hl
        ld a,(ix+2)                             ; not-address: the entry's width
        srl a
        ld hl,(v_x)
        call middle
        rrca
        rrca
        rrca
        and 0x1F
        ld e,a
        ld d,0
        pop hl
        add hl,de
        ld de,SITE_LOCAL_BUFCOLOURS
        add hl,de
        ld a,(hl)
        and 0x38                                ; not-address: the paper
        ret nz
        ld a,PAL_SPACE
        ld (v_pal),a
        ret
; A = half a size, HL = a signed place -> A = their sum, held inside the view (0-191)
middle: ld e,a
        ld d,0
        add hl,de
        bit 7,h
        jr z,.p
        xor a
        ret
.p:     ld a,h
        or a
        jr nz,.m
        ld a,l
        cp 192                                  ; not-address: the view
        ret c
.m:     ld a,191                                ; not-address
        ret

; the pieces of the figure at (v_x, v_y)
emit:   ld a,(ix+1)                             ; the kind's palette block
        ld (v_pal),a
        cp PAL_EFFECT
neg_space: call z,space
        ld a,(v_first)
        ld (v_place),a
        ld a,(ix+0)
        ld (v_left),a
        ld hl,(v_pc)
o_piece: ld a,(v_n)
        cp 128                                  ; not-address: sprites
        ret nc
        nextreg 0x34,a
        inc a
        ld (v_n),a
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
        ld de,32                                ; not-address: the sprites' origin
        add hl,de
        ld a,l
        nextreg 0x35,a
        ld a,h
        and 1
        ld c,a                                  ; C = x's ninth bit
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
        ld de,32                                ; not-address
neg_y:  add hl,de
        ld a,l
        nextreg 0x36,a
        ld a,h
        and 1
        ld b,a                                  ; B = y's ninth bit
        ld a,(v_n)                              ; the shadow of the sprite's place, for the printer
        dec a
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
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
        pop hl
        ld a,(v_turns)
        and 1
        jr z,.m
        ld a,8                                  ; not-address: mirrored in x
.m:     or c
        ld c,a
        ld a,(v_turns)
        and 2
        add a,a                                 ; bit 2: mirrored in y
        or c
        ld c,a
        ld a,(v_pal)
        or c
        nextreg 0x37,a
        ld a,(v_place)
        srl a
        or 0xC0                                 ; on show, five bytes
        nextreg 0x38,a
        ld a,(v_place)
        rrca
        rrca
        and 0x40                                ; the half
        or 0x80                                 ; four bits a dot
        or b
        nextreg 0x39,a
        ld a,(v_place)
        inc a
        ld (v_place),a
        ld a,(v_left)
        dec a
        ld (v_left),a
        jp nz,o_piece
        ret

; the other half of the pattern memory is free: forget what is where
flush:  ld a,(v_half)
        xor HALF
        ld (v_half),a
        xor a
        ld (v_fill),a
        ld hl,(v_pics)
        inc hl
        inc hl
        inc hl
        ld de,9                                 ; not-address: an entry's bytes
        ld a,(v_count)
        ld b,a
.f:     ld (hl),0xFF
        add hl,de
        djnz .f
        ret

; IX = a picture's entry: its patterns go to the next places
upload: ld a,(v_fill)
        ld hl,v_half
        add a,(hl)
        ld (ix+3),a
        ld c,a                                  ; C = the place
        ld a,(v_fill)
        add a,(ix+0)
        ld (v_fill),a
        ld e,(ix+4)
        ld d,(ix+5)                             ; DE = its first pattern in the pages
        ld b,(ix+0)
.l:     push bc
        push de
        ld a,c
        rrca                                    ; the pattern's number, its half in bit 7
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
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
        ld (v_s1),a                             ; before the NEXTREG: an interrupt between puts the same page back
        nextreg 0x51,a
        ld bc,0x8000 + 0x5B                     ; not-address: 128 bytes to the pattern port
.o:     outinb
        djnz .o
        pop de
        inc de
        pop bc
        inc c
        djnz .l
        ld a,0xFF
        ld (v_s1),a
        nextreg 0x51,a
        ret

v_count: db 0                                   ; pictures: stored by the build
        ds 96                                   ; not-address: the stack
HSTACK:
shadow: ds 4 * 128                              ; not-address: x, y of every sprite on show
list:   ds ITEM * MOST
v_was_n: db 0
printed: ds 72                                  ; not-address: 24 rows of 3 bytes
t_keys:                                         ; (key, entry) sorted by key, then the entries and the pieces; stored by the build
code_end:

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

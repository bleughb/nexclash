; Draconus (Zeppelin Games, 48K): every figure as a hardware sprite over the game's own screen.
; Engine nexclash/draconus.py, facts games/draconus.md; every game address is a SITE_* name (docs/sites/draconus.json).
; The game draws its figures into a back buffer, copies the buffer to the screen and restores it. Here the drawer runs as it
; did but for its one store (the build writes NOP there): the buffer holds no figure, the restore writes back what it saved.
; Two hooks note what is drawn (frame, place, turned), the hook behind the copy shows the noted figures as sprites, the hooks
; at the screen clears take them off. The pictures are 4-bit patterns in pages at slot 1, loaded into the sprites' memory in
; halves of 64 patterns as they are shown.
; Entries: free bytes of the 48K ROM (the build's own alt ROM image). The rest: a page at slot 0 with its own stack and its own
; IM 2 table. No hook holds interrupts off: while the page is mapped, I points at the page's table, and an interrupt goes through
; hlib_r_isr to the game's own routine with the ROM at both slots, at the game's speed, on the game's stack; its fetches are
; kept in R.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_PAT  EQU 28                                  ; not-address: the pictures' patterns, 64 a page, at slot 1
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin, outside the game's memory
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
I_GAME  EQU 0xFE                                ; not-address: the game's I
I_HOOK  EQU 0x01                                ; not-address: I while the hooks' page is mapped
MOST    EQU 24                                  ; not-address: figures a pass holds
HALF    EQU 64                                  ; not-address: pattern places of one half
OTHERS  EQU 35                                  ; not-address: the first of the other pictures in the table
NPIC    EQU OTHERS + 104                        ; not-address: pictures' numbers
        INCLUDE "lib/hlib_speed.asm"

; what the original's R gets from a site to where the game goes on, less the hook's fetches (measured by the verify)
D_PLAYER EQU 105 ; not-address: R
D_OTHER EQU 105 ; not-address: R
D_COPY EQU 102 ; not-address: R
D_CLEAR EQU 105 ; not-address: R
D_CLS EQU 105 ; not-address: R

; =============================== entries, in the alt ROM ===============================
        ORG ROM_ORG
t_player: call enter
        call h_player
        call leave
        jp SITE_LOCAL_PLAYER_COPY
t_other: call enter
        call h_other
        call leave
        jp SITE_LOCAL_OTHER_PLACE
t_copy: call SITE_LOCAL_COPY_BODY
        call enter
        call h_copy
        call leave
neg_ix: nop                                     ; (planted fault: IX lost)
        nop
        ret
t_clear: call enter
        call h_clear
        call leave
        jp SITE_LOCAL_CLEAR_BODY
t_cls:  call enter
        call h_cls
        call leave
        jp SITE_LOCAL_CLS_BODY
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
        di                                      ; the routine's EI: not between here and the page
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
v_cnt:  db 0                                    ; figures noted
v_was:  db 0                                    ; sprites on show
v_n:    db 0
v_fill: db 0
v_half: db 0
v_try:  db 0
v_at:   db 0
v_x:    dw 0
v_y:    dw 0
v_wide: dw 0
v_mir:  db 0
v_pal:  db 0
v_left: db 0
v_place: db 0
list:   ds 4 * MOST                             ; picture, turned, column, line

        ds 0x100 - $                            ; not-address: the IM 2 table of I_HOOK: 257 bytes of 3
        ds 257,3                                ; not-address
        DEFINE HLIB_R_ISR isr_wrap
HLIB_V_R EQU v_r
RSET    EQU 32                                  ; not-address: hlib_r_isr - hlib_r_set, asserted below
        ds 0x303 - RSET - $                     ; not-address: so that hlib_r_isr itself stands where the table's vector points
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
        MACRO UNHOOK delta
        ld a,delta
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

; where the registers HOOK pushed stand, counted from the hooks' stack top
S_AF    EQU HSTACK - 4                          ; (below the call's return address)
S_DE    EQU HSTACK - 8

; ---- the player's part: A frame, the place in the game's variables ------------------------------------------------------------
h_player: HOOK
        ld a,(S_AF + 1)
        cp OTHERS
        jr nc,hp_x
        ld b,a                                  ; B = picture
        ld a,(SITE_LOCAL_VAR_TURNED)
        or a
        jr z,.n
        ld a,1
.n:     ld c,a                                  ; C = turned
        ld de,(SITE_LOCAL_VAR_PLACE)            ; D = column, E = line
neg_player: call note
hp_x:   UNHOOK D_PLAYER
; ---- another figure: A frame, bit 7 turned; DE the place --------------------------------------------------------------------
h_other: HOOK
        ld a,(S_AF + 1)
        ld c,0
        bit 7,a
        jr z,.p
        inc c
.p:     and 0x7F
        add a,OTHERS
        cp NPIC
        jr nc,ho_x
        ld b,a
        ld de,(S_DE)
neg_other: call note
ho_x:   UNHOOK D_OTHER
; B picture, C turned, D column, E line -> the list
note:   ld a,(v_cnt)
        cp MOST
        ret nc
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        push de
        ld de,list
        add hl,de
        pop de
        ld (hl),b
        inc hl
        ld (hl),c
        inc hl
        ld (hl),d
        inc hl
        ld (hl),e
        inc a
        ld (v_cnt),a
        ret

h_copy: HOOK
neg_copy: call show
        UNHOOK D_COPY
h_clear: HOOK
neg_clear: call hide
        UNHOOK D_CLEAR
h_cls:  HOOK
neg_cls: call hide
        UNHOOK D_CLS

hide:   xor a
        ld (v_cnt),a
        ld (v_n),a
        jp c_off

; ---- the noted figures -> sprites, in the order they were drawn (the later in front) ------------------------------------------
show:   ld a,3
        ld (v_try),a
s_again: xor a
s_up:   ld (v_at),a
        ld hl,v_cnt
        cp (hl)
        jr nc,s_emit
        call item                               ; IX = its picture, carry: none
        jr c,s_un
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
        jr c,s_next
        ld a,(ix+3)                             ; not-address: a field of the entry
        inc a
        call nz,one
s_next: ld a,(v_at)
        inc a
        jr s_em
s_done: xor a
neg_keep: ld (v_cnt),a
c_off:  ld a,(v_was)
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

; A = the list's number -> IX = the picture's entry (carry: no picture), HL = the list's place
item:   ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,list
        add hl,de
        push hl
        ld a,(hl)
        ld l,a
        ld h,0
        add hl,hl
        ld de,t_index
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        pop hl
        ld a,d
        or e
        scf
        ret z
        push de
        pop ix
        and a
        ret

; IX = a picture's entry, HL = its place in the list
one:    inc hl
        ld a,(hl)
        ld (v_mir),a
        inc hl
        ld d,(hl)                               ; column
        inc hl
        ld c,(hl)                               ; line
        ld a,d                                  ; x = column, signed, * 8
        rla
        sbc a,a
        ld h,a
        ld l,d
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,32                                ; not-address: the sprites' origin
        add hl,de
        ld (v_x),hl
        ld a,c                                  ; y = line, from 176 up above the top
        ld h,0
        cp 176                                  ; not-address: the buffer's lines
        jr c,.y
        dec h
.y:     ld l,a
neg_y:  ld de,48                                ; not-address: the view's top 16, the sprites' origin 32
        add hl,de
        ld (v_y),hl
        ld a,(ix+1)
        ld (v_pal),a
        ld a,(ix+2)
        sub 16                                  ; not-address: a sprite's dots
        ld l,a
        sbc a,a
        ld h,a
        ld (v_wide),hl                          ; width - 16
        ld a,(ix+3)                             ; not-address: a field of the entry
        ld (v_place),a
        ld a,(ix+0)
        ld (v_left),a
        ld l,(ix+6)
        ld h,(ix+7)                             ; HL = the pieces' places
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
        ld a,(v_mir)
        or a
        jr z,o_plain
        push hl
        ld hl,(v_wide)                          ; turned: width - 16 - dx
        and a
neg_mirx: sbc hl,de
        ex de,hl
        pop hl
o_plain: push hl
        ld hl,(v_x)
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
        push hl
        ld hl,(v_y)
        add hl,de
        ld a,l
        nextreg 0x36,a
        ld a,h
        and 1
        ld b,a                                  ; B = y's ninth bit
        pop hl
        ld a,(v_mir)
        or a
        jr z,.m
        ld a,8                                  ; not-address: mirrored in x
.m:     or c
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
        jr nz,o_piece
        ret

; the other half of the pattern memory is free: forget what is where
flush:  ld a,(v_half)
        xor HALF
        ld (v_half),a
        xor a
        ld (v_fill),a
        ld hl,t_pics + 3
        ld de,8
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
t_index: ds 2 * NPIC                            ; a picture's number -> its entry; stored by the build
t_pics:                                         ; pieces, colours, width, place, first pattern, the pieces' list; stored by the build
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
        nextreg 0x19,239                        ; the view: 30 columns
        nextreg 0x19,16
        nextreg 0x19,191
        nextreg 0x15,0x01                       ; sprites on, the later one in front
        ret
setup_end:
entries EQU setup_end                           ; 256 bytes behind the code: stored by the build

        SAVEBIN "drac_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "drac_code.bin",code,code_end-code
        SAVEBIN "drac_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

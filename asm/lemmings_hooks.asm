; Lemmings (128K): the lemmings, the bombers' numbers and the cursor as hardware sprites over the game's own screen.
; Engine nexclash/lemmings.py, facts games/lemmings.md, addresses docs/sites/lemmings.json.
; The game copies the level to the hidden screen, draws every lemming into it and shows it in the interrupt of its HALT. Here a
; lemming's draw is left out: its ready-made patterns and places go to the sprite set that is not on show, one lemming in the time
; of one draw; the rest of that time is waited. The flip then changes screen and sprite set together.
; Port 0x7FFD: the interrupt writes it at any moment, which puts slots 0, 1, 6 and 7 back. r_draw and r_num run with interrupts on:
; their code and variables lie in slot 3 (never put back), r_draw reads its table and patterns through slots 6 and 7 and
; starts again when the mark of the table's page is gone. r_flip runs inside the interrupt (off), its code in slot 6.
; R: not kept: the game has no LD A,R (the verify counts one as a fault), see games/lemmings.md.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 40                                  ; not-address: 8K page of h_flip, at slot 6 (slot 7 holds the game's variables)
PG_TAB  EQU 41                                  ; not-address: page of the pictures' table, at slot 6
CODE_ORG EQU 0xC000                             ; not-address: the place of slot 6
TAB_ORG EQU 0xC000                              ; not-address: the place of slot 6
MARK_AT EQU 0xDFFF                              ; not-address: the last byte of slot 6
MARK    EQU 0xA7                                ; not-address: in the table's page; the game's bank 0 has another byte there
PICLEN  EQU 0x1B18                              ; not-address: bytes of all pictures, 0xCE9A to 0xE9B1
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup (stub bank, at 0xC000)
SETN    EQU 40                                  ; not-address: sprites (and patterns) of a set: 20 lemmings of two
NUM0    EQU 80                                  ; not-address: first sprite of the numbers, 20 a set
NUMN    EQU 20                                  ; not-address: numbers of a set
CURS    EQU 120                                 ; not-address: the cursor's sprite, in front of all
PNUM    EQU 80                                  ; not-address: first pattern of the seven numbers
PCUR    EQU 87                                  ; not-address: the cross, then the box
STATIC  EQU 9                                   ; not-address: patterns that stay
W_NUM   EQU 80                                  ; not-address: the number's turns of 13 T
        INCLUDE "lib/hlib_speed.asm"

; ================= resident, slot 3: the game's free bytes =================
        ORG SITE_LOCAL_SCRATCH_AREA
v_speed: DB 0
v_x:    DB 0                                    ; the lemming's x + 8 on the screen
v_y:    DB 0
v_wait: DB 0
v_k:    DB 0                                    ; the sprite being written
v_set:  DB 0                                    ; the set being filled: 0 or SETN
v_next: DB 0                                    ; its next free sprite
v_num:  DB 0                                    ; numbers noted in this pass
v_npat: DS NUMN                                 ; their patterns' slots
v_pass: DB 0                                    ; a draw loop ran since the last flip

; ---- CALL 0x810A of the draw loop: A = y, HL = x less the picture's offset, IY = the record -------------------------------------
d_door:  ex de,hl
d_orig:  ld a,b
        jp SITE_LOCAL_DRAW_FIGURE
r_draw: ld b,a
        ld a,1
        ld (v_pass),a
        ld a,(SITE_LOCAL_VAR_LEAVING)
        inc a
        jr nz,d_orig                             ; the level fades: the game draws in the fading colour
        or b
        jp m,d_orig                              ; from line 128 on: not converted
        ex de,hl                                ; DE = x
        ld a,(iy+10)
        sub low SITE_LOCAL_PICTURES
        ld l,a
        ld a,(iy+11)
        sbc a,high SITE_LOCAL_PICTURES
        ld h,a                                  ; HL = place in the table
        ld a,l
        sub low PICLEN
        ld a,h
        sbc a,high PICLEN
        jr nc,d_door                             ; doors, water, flames: the game draws them
neg_scroll:
        push hl
        ld hl,(SITE_LOCAL_VAR_SCROLL)
        ex de,hl
        add hl,16                               ; not-address: the game's own offset
        or a
        sbc hl,de
        pop de
        ld a,h
        or a
        ret nz
        ld a,l
        cp 248                                  ; not-address: the game's own limit
        ret nc
        ld (v_x),a
        ld a,b
        ld (v_y),a
        set 7,d
        set 6,d                                 ; DE = the picture's entry, slot 6
        HLIB_SPEED_IN v_speed
d_again: nextreg 0x56,PG_TAB
        ld h,d
        ld l,e
        ld a,(v_next)
        ld (v_k),a
        ld a,(hl)
        nextreg 0x57,a                          ; its patterns' page
        inc hl
        push de
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = its patterns
        inc hl
        ld a,(hl)
        ld (v_wait),a
        inc hl
        ld a,(hl)
        inc hl
        and 1
        inc a
        ld b,a                                  ; one sprite or two
        ld a,(MARK_AT)
        cp MARK
        jr nz,d_lost
d_spr:   push bc
        push de
        ld a,(v_x)
        add a,(hl)
        ld c,a
        ld a,0
        adc a,a
        ld b,a                                  ; BC = X
        inc hl
        ld a,(v_y)
        add a,(hl)
        inc hl
        ex (sp),hl                              ; HL = patterns, the table's place on the stack
        ld e,a
        ld a,(v_k)
        ld d,a
        call put
        ld a,(v_k)
        inc a
        ld (v_k),a
        ld a,d
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a                               ; the pattern of the same number
        ld bc,0x805B                            ; not-address: 128 bytes to port 0x5B
        otir
        ex de,hl
        pop hl
        pop bc
        djnz d_spr
d_lost:  pop de
        ld a,(MARK_AT)
        cp MARK
neg_again:
        jr nz,d_again                            ; an interrupt put the slots back: once more
        ld a,(v_k)
        ld (v_next),a
neg_slot:
        nextreg 0x56,0                          ; not-address: bank 0, as on entry
        nextreg 0x57,1                          ; not-address: bank 0, as on entry
        HLIB_SPEED_OUT_A v_speed
        ld a,(v_wait)
        ld b,a
neg_wait: djnz neg_wait                         ; 13 T a turn: the rest of the game's own draw
        ret

; A = sprite, BC = X, E = Y, D = pattern: a sprite that is not yet on show. -> D = the pattern as port 0x303B takes it. AF, BC lost
put:    push bc
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        pop bc
        ld a,c
        out (0x57),a
        ld a,e
        out (0x57),a
        ld a,b
        out (0x57),a
        ld a,d
        rrca
        ld d,a                                  ; bit 7 = the half, bits 0-5 the slot
        and 0x3F
        or 0x40
        out (0x57),a
        ld a,d
        rrca
        or 0x80                                 ; not-address: four bits a dot
        and 0xC0
        out (0x57),a
        ret

; ---- CALL 0x810D of a bomber's number: B = x less 8, C = y, IX = the number's picture ------------------------------------------
r_num:  ld a,(SITE_LOCAL_VAR_LEAVING)
        inc a
        jr nz,n_orig
        ld a,b
        add a,8
        ret c
        ld b,0
        bit 7,c
        ret nz
        ld d,c
        add a,31                                ; not-address: sprite X 32 is screen 0, less the margin
        ld c,a
        rl b
        ld a,d
        add a,31                                ; not-address: the same for Y
        ld e,a
        ld a,ixl
        sub low SITE_LOCAL_NUMBERS
        rrca
        rrca
        rrca
        add a,PNUM
        ld d,a
        ld a,(v_set)
        srl a
        add a,NUM0
        ld hl,v_num
        add a,(hl)                              ; its sprite
neg_num: call put
        ld a,(hl)
        inc (hl)
        ld hl,v_npat
        add hl,a
        ld a,d
        and 0x3F
        ld (hl),a
        ld b,W_NUM
n_w:     djnz n_w
        ret
n_orig:  jp SITE_LOCAL_DRAW_MARK

; ---- CALL 0x8104 in the interrupt: the flip ------------------------------------------------------------------------------------
r_flip: call SITE_LOCAL_SHOW_SCREEN
        push af
        push bc
        push de
        push hl
        nextreg 0x56,PG_HOOK
neg_flip: call h_flip
        nextreg 0x56,0                          ; not-address: bank 0, the interrupt's own
        pop hl
        pop de
        pop bc
        pop af
        ret
res_end:

; ================= slot 6: the change of the sprite sets =================
        ORG CODE_ORG
h_flip: HLIB_SPEED_IN_ABC v_speed
        ; the set on show goes off: only the sprites it showed (all others of a set are hidden already)
        ld hl,v_gone
        ld a,(hl)
        nextreg 0x34,a
        inc hl
        ld b,(hl)
        inc hl
neg_old: call f_hide
        ld a,(hl)
        nextreg 0x34,a
        inc hl
        ld b,(hl)
        call f_hide
        ld hl,v_pass
        ld b,(hl)
        ld (hl),0
        ld a,(SITE_LOCAL_VAR_LEAVING)
        inc a
        jp nz,f_off
        or b
        jp z,f_off                              ; no draw loop: a card, a menu
        ; the outline, the number's ring and the cursor's edge in the paper of the level: their own three entries, no other
        ld a,(v_line)
        or a
        jr z,f_sets
        ld a,(SITE_LOCAL_VAR_INK)
        rrca
        rrca
        rrca
        and 15
        ld hl,papers
        add hl,a
        nextreg 0x43,0x20                       ; not-address: the sprites' first palette
        nextreg 0x40,3                          ; not-address: the outline's entry
        ld a,(hl)
neg_paper: nextreg 0x41,a
        nextreg 0x40,8                          ; not-address: the ring round a number
        nextreg 0x41,a
        nextreg 0x40,10                         ; not-address: the ground the cursor clears round itself
        nextreg 0x41,a
        nextreg 0x43,0
f_sets: ld a,(v_set)
        nextreg 0x34,a
        ld c,a
        ld hl,v_gone
        ld (hl),a
        inc hl
        ld a,(v_next)
        sub c
        ld (hl),a
        inc hl
        jr z,f_none
        ld b,a
f_on:   ld a,c
        srl a
        or 0xC0
        nextreg 0x78,a                          ; the third attribute, then the next sprite
        inc c
        djnz f_on
f_none: ld a,(v_set)
        srl a
        add a,NUM0
        nextreg 0x34,a
        ld (hl),a
        inc hl
        ld a,(v_num)
        ld (hl),a
        or a
        jr z,f_cur
        ld b,a
        ld hl,v_npat
f_non:  ld a,(hl)
        inc hl
        or 0xC0
        nextreg 0x78,a
        djnz f_non
f_cur:  ; the cursor over the one the game has just drawn
        ld a,(SITE_LOCAL_CURSOR_X)
        add a,8                                 ; not-address: the game's own offset
        ld hl,SITE_LOCAL_CURSOR_Y
        jr c,f_nocur
        bit 7,(hl)
        jr nz,f_nocur
        ld b,0
        add a,31                                ; not-address: 32 less the margin
        ld c,a
        rl b
        ld a,(hl)
        add a,31                                ; not-address: 32 less the margin
        ld e,a
        ld a,(SITE_LOCAL_CURSOR_KIND)
        and 1
        add a,PCUR
        ld d,a
        ld a,CURS
        call put
        ld a,d
        and 0x3F
        or 0xC0
        jr f_put
f_nocur: ld a,0x40
f_put:  nextreg 0x34,CURS
        nextreg 0x38,a
        nextreg 0x15,1                          ; sprites on
f_swap: ld a,(v_set)
        xor SETN
        ld (v_set),a
        ld (v_next),a
        xor a
        ld (v_num),a
        HLIB_SPEED_OUT_A v_speed
        ret
f_off:
neg_off: nextreg 0x15,0                         ; not-address: no sprites
        xor a
        ld (v_gone+1),a
        ld (v_gone+3),a
        jr f_swap
f_hide: ld a,b
        or a
        ret z
f_no:   nextreg 0x78,0x40
        djnz f_no
        ret
v_gone: DB 0,0,NUM0,0                           ; the sprites on show: first, how many; the numbers: first, how many
v_line: DB 1                                    ; 0: painted colours of these three stay
papers: DB 0x00,0x02,0xA0,0xA2,0x14,0x16,0xB4,0xB6      ; the eight papers, then bright
        DB 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF
code_end:

; ================= the loader stub's set-up =================
        ORG SETUP_ORG
setup:  ld (stub_sp),sp
        ld sp,stack_top
        nextreg 0x15,0                          ; no sprites before the first flip
        nextreg 0x4B,0x00                       ; not-address: index 0 see-through
        nextreg 0x43,0x20                       ; not-address: the sprites' first palette
        nextreg 0x40,0
        ld hl,colours
        ld b,32                                 ; two bytes a colour: nine bits
s_col:   ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz s_col
        nextreg 0x43,0x00
        nextreg 0x1C,2                          ; not-address: the sprites' window from its first value
        nextreg 0x19,8                          ; not-address: x 8
        nextreg 0x19,247                        ; not-address: to 247
        nextreg 0x19,0
        nextreg 0x19,127                        ; not-address: lines 0 to 127
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld b,128                                ; not-address: every sprite off
s_off:   xor a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        out (0x57),a
        djnz s_off
        ld a,(statics)
        nextreg 0x57,a                          ; the patterns that stay
        ld hl,(statics+1)
        ld a,PNUM/2
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld a,STATIC
s_pat:   ld bc,0x805B                            ; not-address: 128 bytes to port 0x5B
        otir
        dec a
        jr nz,s_pat
        nextreg 0x57,21                         ; not-address: the stub's own upper page again
        ld sp,(stub_sp)
        ret
stub_sp: DW 0
        DS 64
stack_top:
colours: DS 32
statics: DS 3
setup_end:

        SAVEBIN "lemmings_area.bin",SITE_LOCAL_SCRATCH_AREA,res_end-SITE_LOCAL_SCRATCH_AREA
        SAVEBIN "lemmings_code.bin",CODE_ORG,code_end-CODE_ORG
        SAVEBIN "lemmings_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

; IK+ (System 3 1987, 48K): the three fighters, the bonus round's balls and the shield as hardware sprites over the game's picture.
; Engine nexclash/ik_plus.py, facts games/ik_plus.md; the game's places are SITE_* names (docs/sites/ik_plus.json).
; The game composes a picture in a back buffer and copies it to the screen. Here only the two stores that put a fighter's dots into the
; buffer are left out while he has a sprite; all else of the game runs. Hooks note what is drawn; at the copy the patterns of the noted
; pictures go into the half of the pattern memory that is not shown, the game's own copy runs at 28 MHz, the attributes are written
; behind it, and the time the game would have taken is waited.
; Entries: free bytes of the 48K ROM (the build's own alt ROM image). The rest: a page at slot 0 with its own stack, the pictures at
; slot 1. No hook holds interrupts off: the Next's interrupt pulse is 32 CPU T, 1 us at 28 MHz, so any DI there loses the frame's
; interrupt (13 to 31 of 2,900 in the emulator while the hooks had DI) and with it the game's music step and clock step.
; An interrupt inside a hook goes through hlib_r_isr (the game's IM 2 vector is a JR at 0xFFFF whose offset is byte 0 of slot 0: the
; page's byte 0 is 0, so it lands on the JP at 1): the game's routine runs with its own memory (both slots the ROM: its noise sound
; reads ROM bytes), at the game's speed and on the game's stack; its fetches are kept in R.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_DESC EQU 27                                  ; not-address: the pictures' lists, at slot 1
PG_PAT  EQU 28                                  ; not-address: the pictures' patterns, 64 a page, at slot 1
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin, outside the game's memory
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
MOST    EQU 16                                  ; not-address: notes a list holds
HALF    EQU 64                                  ; not-address: pattern places of one half
NPIC    EQU 70                                  ; not-address: fighter pose numbers with a place
BALLID  EQU NPIC                                ; not-address: the balls' 32 pictures
SHID    EQU NPIC + 32                           ; not-address: the shield's 3
TOP     EQU 104                                 ; not-address: screen line of the buffer's first line
        INCLUDE "lib/hlib_speed.asm"

; what the original's R gets from a site to where the game goes on, less the hook's fetches (measured by the verify)
D_CLEAR EQU 110                                   ; not-address: R
D_FIGHT EQU 111                                   ; not-address: R
D_REF   EQU 110                                   ; not-address: R
D_E     EQU 110                                   ; not-address: R
D_BALL  EQU 110                                   ; not-address: R
D_SHLD  EQU 110                                   ; not-address: R
D_COPY  EQU 20                                   ; not-address: R

; =============================== entries, in the alt ROM image ===============================
        MACRO ENTER
        nextreg 0x50,PG_HOOK
        ld (v_sp),sp
        ld sp,HSTACK
        ENDM
        MACRO LEAVE
        ld sp,(v_sp)
        nextreg 0x50,0xFF
        ENDM
        ORG ROM_ORG
t_clear: ENTER
        call h_clear
        LEAVE
        ld hl,SITE_LOCAL_BUFFER
        ret
t_fight: ENTER
        call h_fight
        LEAVE
        jp SITE_LOCAL_FIGHTER_DRAW
t_ref:  ENTER
        call h_ref
        LEAVE
        ld a,(SITE_LOCAL_REFEREE_FRAME)
        ret
t_e:    ENTER
        call h_e
        LEAVE
        ld e,(iy+0x58)                          ; not-address: the ball record's picture byte
        ret
t_ball: ENTER
        call h_ball
        LEAVE
        ld d,high SITE_LOCAL_BUFFER
        add hl,de
        ret
t_shield: ENTER
        call h_shield
        LEAVE
        ld bc,0x1503                            ; not-address: 21 lines, 3 bytes
        ret
t_copy: ENTER
        call h_pre
        ld hl,SITE_LOCAL_BUFFER
        call SITE_LOCAL_COPY_BODY
        call h_post
        LEAVE
        ret
; the game's interrupt routine, with the ROM at both slots
isr_rom: nextreg 0x50,0xFF
        call SITE_LOCAL_ISR_ENTRY
        nextreg 0x50,PG_HOOK
        jp isr_back
rom_end:

; =============================== the hooks' page ===============================
        ORG 0x0000                              ; not-address: slot 0
code:   db 0                                    ; not-address: IM 2: the offset of the game's JR at 0xFFFF
        jp hlib_r_isr
        DEFINE HLIB_R_ISR isr_wrap
HLIB_V_R EQU v_r
        INCLUDE "lib/hlib_r.asm"

; The game's routine for an interrupt inside a hook (called by hlib_r_isr). Every path fetches the same: ISR_OWN = the fetches from
; here through the LD A,R at the end (the routine's own not counted) and the two behind LD R,A, taken off R there.
ISR_OWN EQU 42                                  ; not-address: fetches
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

; 1 while a hook runs at 28 MHz
        MACRO FAST_ON
        ld a,1
        ld (v_fast),a
        ENDM
        MACRO FAST_OFF
        xor a
        ld (v_fast),a
        ENDM
        MACRO SLOT1_SET page
        ld a,page
        ld (v_s1),a                             ; before the NEXTREG: an interrupt between puts the same page back
        nextreg 0x51,a
        ENDM

; a short hook: R kept, 28 MHz, AF BC DE HL saved; the interrupt state is left as the game has it
        MACRO BEGIN
        HLIB_R_IN
        ld (v_a),a
        push af
        HLIB_SPEED_IN v_speed
        FAST_ON
        push bc
        push de
        push hl
        ENDM
        MACRO END delta
        pop hl
        pop de
        pop bc
        FAST_OFF
        HLIB_SPEED_OUT v_speed
        ld a,delta
        call hlib_r_set
        HLIB_R_OUT
        pop af
        ret
        ENDM

h_clear: BEGIN
        xor a
neg_clear: ld (v_n),a
        ld (v_front),a
        ld (v_wipe),a
neg_ix: ds 4                                    ; four NOPs (a broken build loses IX here)
        END D_CLEAR

; a changed referee picture clears the buffer's lines 0-23 (fighters' heads with them, for one picture); the sprites keep
; them unless v_blink says otherwise
h_ref:  BEGIN
        ld a,(v_blink)
        ld c,a
        ld a,(SITE_LOCAL_REFEREE_FRAME)
        ld hl,SITE_LOCAL_REFEREE_LAST
        cp (hl)
        jr nz,rf_w
        ld c,0
rf_w:   ld a,c
        ld (v_wipe),a
        ld a,1
neg_ref: ld (v_front),a
        END D_REF

h_e:    BEGIN
        ld a,(iy+0x58)                          ; not-address: the ball record's picture byte
neg_e:  ld (v_e),a
        END D_E

; A = pose, D = the fighter's table page, HL = buffer place (column)
h_fight: BEGIN
        ld a,(v_a)
        ld (v_pose),a
        ld a,l
        and 31                                  ; not-address: column
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld (v_x),hl
        ld a,TOP
        ld (v_y),a
        ld a,d                                  ; the suit goes by the table that draws it
        ld c,0
        cp low SITE_LOCAL_PAGE_WHITE
        jr z,fi_b
        ld c,0x10                               ; not-address: palette block 1
        cp low SITE_LOCAL_PAGE_GREY
        jr z,fi_b
neg_block: ld c,0x20                            ; not-address: palette block 2
fi_b:     ld a,(SITE_LOCAL_MIRROR)
        or a
        jr z,fi_m
        ld a,c
        or 8                                    ; not-address: mirror x
        ld c,a
fi_m:     ld a,c
        ld (v_attrbyte),a
        ld a,(v_pose)
        cp NPIC
        jr nc,fi_unknown
        ld e,a
        ld d,0
        ld hl,t_has
        add hl,de
        ld a,(hl)                               ; 0 = no picture, else its cells; bit 7: the stores stay
        or a
        jr z,fi_unknown
        ld b,a
        ld c,0                                  ; NOP
        bit 7,a
        jr z,fi_put
        ld c,0x77                               ; not-address: LD (HL),A, the game's own
fi_put:   ld a,c
neg_store: ld (SITE_LOCAL_STORE_PLAIN),a
neg_store2: ld (SITE_LOCAL_STORE_MIRRORED),a
        ld a,c                                  ; the stores left out save 3 T a byte: owed
        or a
        jr nz,fi_note
        ld e,b
        ld d,0
        ld hl,(v_extra)
        add hl,de
        ld (v_extra),hl
fi_note:  ld a,(v_pose)
        ld l,a
        ld h,0
neg_fight: call note
        jr fi_x
fi_unknown: ld hl,(v_unknown)
        inc hl
        ld (v_unknown),hl
        ld a,0x77                               ; not-address: LD (HL),A
        ld (SITE_LOCAL_STORE_PLAIN),a
        ld (SITE_LOCAL_STORE_MIRRORED),a
fi_x:     END D_FIGHT

; the word on the stack's high byte = the ball's whole x dot, HL = its line * 32, IX = the phase table's entry
h_ball: BEGIN
        ld a,h
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,l
        rlca
        rlca
        rlca
        and 7
        or b                                    ; A = HL / 32
        add a,TOP
        ld (v_y),a
        ld hl,(v_sp)                            ; the game's PUSH AF above the return address: A = the whole x dot
        inc hl
        inc hl
        inc hl
        ld l,(hl)
        ld h,0
        ld (v_x),hl
        ld a,0x30                               ; not-address: palette block 3
        ld (v_attrbyte),a
        ld a,(v_e)
        or a
        ld c,BALLID
        jr z,.p
        cp 30                                   ; not-address: the second picture
        ld c,BALLID + 16
        jr nz,ba_unknown
.p:     ld a,ixl
        sub low SITE_LOCAL_PHASES
        cp 16                                   ; not-address: phases
        jr nc,ba_unknown
        add a,c
        ld l,a
        ld h,0
neg_ball: call note
        jr ba_x
ba_unknown: ld hl,(v_unknown)
        inc hl
        ld (v_unknown),hl
ba_x:     END D_BALL

; A = the shield's picture offset (0, 21 or 42), HL = buffer place
h_shield: BEGIN
        ld a,(v_a)
        ld c,a
        ld a,l
        and 31                                  ; not-address: column
        ld e,a
        ld a,h
        sub high SITE_LOCAL_BUFFER
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,l
        rlca
        rlca
        rlca
        and 7
        or b
        add a,TOP
        ld (v_y),a
        ex de,hl
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld (v_x),hl
        ld a,0x30                               ; not-address: palette block 3
        ld (v_attrbyte),a
        ld a,c
        ld l,SHID
        or a
        jr z,.n
        inc l
        cp 21                                   ; not-address: bytes of a picture
        jr z,.n
        inc l
        cp 42                                   ; not-address: the third
        jr nz,sh_unknown
.n:     ld h,0
neg_shield: call note
        jr sh_x
sh_unknown: ld hl,(v_unknown)
        inc hl
        ld (v_unknown),hl
sh_x:     END D_SHLD

; HL = picture number: the note v_x, v_y, v_attrbyte behind it
note:   ld a,(v_n)
        cp MOST
        ret nc
        inc a
        ld (v_n),a
        dec a
        add a,a
        ld e,a
        add a,a
        add a,e                                 ; * 6
        ld e,a
        ld d,0
        push hl
        ld hl,v_notes
        add hl,de
        pop de
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ex de,hl
        ld hl,v_x
        ld bc,4
        ldir
        ret

; ---- the copy of the buffer to the screen: the sprites go with it -----------------------------------------------------------
h_pre:  HLIB_R_IN
        push af
        push bc
        push de
        push hl
        push ix
        call line
        ld (v_t0),hl
        HLIB_SPEED_IN v_speed
        FAST_ON
        call build
        pop ix
        pop hl
        pop de
        pop bc
        pop af
        ret

; HL = the raster line; read again when its high bit changed under the read (an interrupt takes many lines)
line:   ld bc,HW_PORT_NEXT_REG_SELECT
.r:     ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        ld h,a
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in l,(c)
        dec b
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        dec b
        and 1
        cp h
        jr nz,.r
        ret

h_post: push af
        push bc
        push de
        push hl
        push ix
        call show
        call line
        ld de,(v_t0)
        or a
        sbc hl,de
        jr nc,.a
        ld de,312                               ; not-address: lines of a frame
        add hl,de
.a:     ld d,h                                  ; units of 26 T: lines * 224 / 26, nearly lines * 69 / 8
        ld e,l
        add hl,hl
        add hl,hl
        ld b,h
        ld c,l                                  ; 4 n
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl                               ; 64 n
        add hl,bc
        add hl,de                               ; 69 n
        DUP 3
        srl h
        rr l
        EDUP
        ex de,hl                                ; DE = the lines' time
        ld hl,(c_copy)
        ld bc,(v_extra)
        add hl,bc
        or a
        sbc hl,de                               ; what is still owed (signed)
        ld bc,0
        bit 7,h
        jr z,.pay
        ld (v_extra),hl
        ld h,b
        ld l,c
        jr .owed
.pay:   ld (v_extra),bc
.owed:  FAST_OFF
        HLIB_SPEED_OUT v_speed                  ; the wait below is the game's time
        ld a,h
        or l
        jr z,cp_paid
        ld b,h
        ld c,l
neg_pay:
pay_l:  dec bc
        ld a,b
        or c
        jr nz,pay_l
cp_paid:  pop ix
        pop hl
        pop de
        ld a,D_COPY
        call hlib_r_set
        pop bc
        pop af
        HLIB_R_OUT
        ret

; the sprites of the new list; the places behind it emptied
show:   ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,(v_count)
        ld e,a
        or a
        jr z,sw_z
        ld d,a
        ld hl,v_attr
        ld bc,0x0057                            ; not-address: the sprite attribute port
neg_show:
.l:     DUP 5
        outinb
        EDUP
        dec d
        jr nz,.l
sw_z:     ld a,(v_was)
        sub e
        jr c,sw_d
        jr z,sw_d
        ld d,a
        ld bc,0x0057                            ; not-address: the sprite attribute port
        xor a
neg_off:
.o:     DUP 4
        out (c),a
        EDUP
        dec d
        jr nz,.o
sw_d:     ld a,e
        ld (v_was),a
        nextreg 0x15,0x01
        ret

; ---- the new list's patterns and attributes ---------------------------------------------------------------------------------
build:  ld a,(v_bank)
        xor HALF
neg_bank: ld (v_bank),a
        ld (v_slot),a
        add a,HALF
        ld (v_end),a
        xor a
        ld (v_count),a
        call boxes
        ld a,(v_n)
        or a
        ret z
        ld b,a
        ld hl,v_notes
.n:     push bc
        ld de,v_id
        ld bc,6
        ldir
        push hl
        call figure
        pop hl
        pop bc
        djnz .n
        ret

; the referee's and the balloon's rectangles this pass: opaque, in front of the fighters. v_boxes: n, then x0, x1 (words), y0, y1
boxes:  xor a
        ld (v_nbox),a
        ld ix,v_boxes
        ld a,(v_wipe)
        or a
        jr z,bx_w
        ld hl,0
        ld (ix+0),l
        ld (ix+1),h
        ld (ix+2),l
        ld (ix+3),2                             ; to dot 512: a wrapped sprite too
        ld (ix+4),TOP
        ld (ix+5),TOP + 24                      ; not-address: the cleared lines
        ld bc,6
        add ix,bc
        ld hl,v_nbox
        inc (hl)
bx_w:   ld a,(v_front)
        or a
        ret z
        ld a,(SITE_LOCAL_REFEREE_FRAME)
        cp 0xFF                                 ; not-address: he is away
        ret z
        ld a,(SITE_LOCAL_REFEREE_COLUMN)
        add a,2
        ld c,4                                  ; not-address: cells wide
        ld d,TOP + 24
        ld e,TOP + 88
        call box
        ld a,(SITE_LOCAL_BALLOON_WIDTH)
        cp 3                                    ; not-address: under 3 cells the game draws none
        ret c
        cp 33                                   ; not-address: no balloon is wider than the screen
        ret nc
        ld c,a
        ld a,(SITE_LOCAL_BALLOON_COLUMN)
        ld d,TOP
        ld e,TOP + 24                           ; not-address: its three rows of cells
; A = column, C = cells wide, D..E lines
box:    ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld (ix+0),l
        ld (ix+1),h
        ld a,c
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(ix+0)
        add a,l
        ld (ix+2),a
        ld a,(ix+1)
        adc a,h
        ld (ix+3),a
        ld (ix+4),d
        ld (ix+5),e
        ld bc,6
        add ix,bc
        ld hl,v_nbox
        inc (hl)
        ret

; one note: its picture's list, then its sprites
figure: ld hl,(v_id)
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld de,SLOT1
        add hl,de
        SLOT1_SET PG_DESC
        ld de,v_desc
        ld bc,64
        ldir
        ld a,(v_desc)
        or a
        jr z,fg_x
        ld b,a
        ld ix,v_desc + 1
fg_s:     push bc
        ld a,(ix+0)                             ; dx, signed
        ld l,a
        rlca
        sbc a,a
        ld h,a
        ld a,(v_nattr)
        and 8
neg_mirr: jr z,fg_plain
        ex de,hl
        ld hl,64                                ; not-address: a 16 dot sprite in the 80 dot box, turned
        or a
        sbc hl,de
fg_plain: ld de,(v_nx)
        add hl,de
        ld (v_sx),hl
        ld a,(ix+1)                             ; dy, signed
        ld l,a
        rlca
        sbc a,a
        ld h,a
        ld a,(v_ny)
        ld e,a
        ld d,0
        add hl,de
        ld (v_sy),hl
        ld l,(ix+2)
        ld h,(ix+3)
        ld (v_pat),hl
        call emit
        ld bc,4
        add ix,bc
        pop bc
        djnz fg_s
fg_x:     SLOT1_SET 0xFF
        ret

; a sprite at v_sx, v_sy; over the right edge the rest on the left (a ball's and the shield's a line down)
emit:   ld hl,(v_sx)
        ld a,h
        cp 1                                    ; not-address: 256 and over
        jr nz,.a
        ld h,0
        ld (v_sx),hl
        call down
.a:     call one
        ld hl,(v_sx)
        ld de,-241
        add hl,de
        ret nc                                  ; sx under 241: all on the screen
        ld hl,(v_sx)
        ld a,h
        or a
        ret nz
        ld de,-256
        add hl,de
        ld (v_sx),hl
        call down
neg_wrap: jp one
down:   ld a,(v_nattr)
        and 0xF0
        cp 0x30                                 ; not-address: a ball or the shield
        ret nz
        ld hl,v_sy
        inc (hl)
        ret

one:    ld a,(v_end)
        ld hl,v_slot
        cp (hl)
        jr z,.full
        xor a
        ld (v_cut),a
        push ix
        call cuts
        ld a,(v_cut)
        or a
        jr nz,.cut
        call place
        jr .s
.cut:   call cutpat
.s:     pop ix
        jr sprite
.full:  ld hl,(v_dropped)
        inc hl
        ld (v_dropped),hl
        ret

; the pattern v_pat into the place v_slot, unless it is there
place:  ld a,(v_slot)
        ld l,a
        ld h,0
        add hl,hl
        ld bc,v_tags
        add hl,bc
        ld de,(v_pat)
        ld a,(hl)
        cp e
        jr nz,.up
        inc hl
        ld a,(hl)
        cp d
        ret z
        dec hl
.up:    ld (hl),e
        inc hl
        ld (hl),d
        call mappat
; HL = 128 bytes into the place v_slot
upload: ld a,(v_slot)
        rrca                                    ; the pattern's number, its half in bit 7
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld bc,0x005B                            ; not-address: the pattern port
        ld a,8
.o:     DUP 16
        outinb
        EDUP
        dec a
        jr nz,.o
        ret
; DE = pattern number -> its page at slot 1, HL = its bytes
mappat: ld a,e                                  ; 64 patterns a page
        rlca
        rlca
        and 3
        ld c,a
        ld a,d
        add a,a
        add a,a
        add a,c
        add a,PG_PAT
        ld (v_s1),a
        nextreg 0x51,a
        ld a,e
        and 0x3F
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        or high SLOT1
        ld h,a
        ret

; the five bytes of the sprite at v_sx, v_sy in the place v_slot
sprite: ld a,(v_count)
        ld e,a
        inc a
        ld (v_count),a
        ld d,5
        mul d,e
        ld hl,v_attr
        add hl,de
        ex de,hl
        ld hl,(v_sx)
        ld bc,32                                ; not-address: the sprites' left border
        add hl,bc
        ld a,l
        ld (de),a
        inc de
        ld a,(v_sy)
        add a,32                                ; not-address: the sprites' top border
        ld (de),a
        inc de
        ld a,h
        and 1
        ld c,a
        ld a,(v_nattr)
        or c
        ld (de),a
        inc de
        ld a,(v_slot)
        srl a                                   ; the pattern's number, its half in the carry
        ld c,a
        ld a,0
        rra
        rrca                                    ; bit 6
        or 0x80                                 ; four bits a dot
        ld b,a
        ld a,c
        or 0xC0                                 ; on show, five bytes
        ld (de),a
        inc de
        ld a,b
        ld (de),a
        ld hl,v_slot
        inc (hl)
        ret

; does the sprite meet a rectangle in front?  v_cut = 1
cuts:   ld a,(v_nbox)
        or a
        ret z
        ld b,a
        ld ix,v_boxes
.b:     call meets
        jr nc,.n
        ld a,1
        ld (v_cut),a
        ret
.n:     ld de,6
        add ix,de
        djnz .b
        ret
; IX = rectangle: carry = the sprite's 16 x 16 meets it
meets:  ld hl,(v_sx)
        ld de,16
        add hl,de                               ; right end
        ld e,(ix+0)
        ld d,(ix+1)
        call sgt                                ; HL > DE ?
        jr nc,.no
        ld l,(ix+2)
        ld h,(ix+3)
        ld de,(v_sx)
        call sgt
        jr nc,.no
        ld a,(v_sy)
        add a,15
        cp (ix+4)
        jr c,.no
        ld a,(v_sy)
        cp (ix+5)
        jr nc,.no
        scf
        ret
.no:    and a
        ret
; carry = HL > DE, both signed
sgt:    ld a,h
        xor 0x80
        ld h,a
        ld a,d
        xor 0x80
        ld d,a
        ex de,hl
        or a
        sbc hl,de                               ; old DE - old HL: borrow when HL > DE
        ret

; the pattern with the rectangles' dots cleared, into the place v_slot (never kept)
cutpat: ld de,(v_pat)
        call mappat
        ld de,v_cutbuf
        ld bc,128
        ldir
        SLOT1_SET PG_DESC
        ld a,(v_slot)
        ld l,a
        ld h,0
        add hl,hl
        ld de,v_tags + 1
        add hl,de
        ld (hl),0xFF
        dec hl
        ld (hl),0xFF
        ld a,(v_nbox)
        ld b,a
        ld ix,v_boxes
cut_b:     push bc
        call meets
neg_cut: call c,clearbox
        ld bc,6
        add ix,bc
        pop bc
        djnz cut_b
        ld hl,v_cutbuf
        jp upload
; IX = rectangle: every dot of the 16 x 16 inside it emptied
clearbox:
        ld l,(ix+0)
        ld h,(ix+1)
        ld de,(v_sx)
        call column
        ld (v_lo),a
        ld l,(ix+2)
        ld h,(ix+3)
        ld de,(v_sx)
        call column
        ld (v_hi),a
        ld a,(v_nattr)
        and 8
        jr z,.u
        ld a,(v_lo)                             ; mirrored: the pattern's column c shows at 15 - c
        ld c,a
        ld a,(v_hi)
        ld b,a
        ld a,16
        sub b
        ld (v_lo),a
        ld a,16
        sub c
        ld (v_hi),a
.u:     ld c,0                                  ; C = row
.r:     ld a,(v_sy)
        add a,c
        cp (ix+4)
        jr c,.next
        cp (ix+5)
        jr nc,.next
        ld a,c
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld de,v_cutbuf
        add hl,de                               ; the row's 8 bytes
        ld a,(v_lo)
        ld b,a
.c:     ld a,(v_hi)
        cp b
        jr z,.next
        jr c,.next
        ld a,b
        srl a
        ld e,a
        ld d,0
        push hl
        add hl,de
        bit 0,b
        ld a,(hl)
        jr nz,.odd
        and 0x0F
        jr .w
.odd:   and 0xF0
.w:     ld (hl),a
        pop hl
        inc b
        jr .c
.next:  inc c
        ld a,c
        cp 16
        jr c,.r
        ret
; HL - DE held to 0..16 -> A
column: or a
        sbc hl,de
        bit 7,h
        jr nz,.z
        ld a,h
        or a
        jr nz,.m
        ld a,l
        cp 17                                   ; not-address: a sprite's width and one
        ret c
.m:     ld a,16
        ret
.z:     xor a
        ret

v_sp:   dw 0
v_r:    ds 4
v_speed: db 0
v_fast: db 0
v_s1:   db 0xFF
v_isp:  dw 0
v_n:    db 0
v_front: db 0
v_e:    db 0
v_a:    db 0
v_pose: db 0
v_x:    dw 0                                    ; the note's four bytes behind the picture number
v_y:    db 0
v_attrbyte: db 0
v_id:   dw 0                                    ; the note being built: number, x, line, attribute byte
v_nx:   dw 0
v_ny:   db 0
v_nattr: db 0
v_sx:   dw 0
v_sy:   dw 0
v_pat:  dw 0
v_bank: db 0
v_slot: db 0
v_end:  db 0
v_count: db 0
v_was:  db 0
v_cut:  db 0
v_lo:   db 0
v_hi:   db 0
v_t0:   dw 0
v_extra: dw 0                                   ; time owed beyond the copy's, in 26 T
v_unknown: dw 0                                 ; draws of a picture the file has not: left to the screen
v_dropped: dw 0                                 ; sprites past a half's places
c_copy: dw 2440                                 ; not-address: the game's copy, in 26 T (measured; data)
v_nbox: db 0
v_blink: db 0                                   ; 1: the lines the game clears are cut from the sprites too (NXC option)
v_wipe: db 0
v_boxes: ds 18
t_has:  ds NPIC                                 ; stored by the build
v_notes: ds 6 * MOST
v_desc: ds 64
v_cutbuf: ds 128
v_attr: ds 5 * 128
v_tags: ds 2 * 128, 0xFF
        ds 160                                  ; not-address: the stack
HSTACK:
code_end:

; =============================== the start-up, called once by the loader stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,colours
        ld b,0                                  ; 256 entries
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,0                          ; the play area above the reflections: lines 104-183
        nextreg 0x19,255
        nextreg 0x19,TOP
        nextreg 0x19,TOP + 79                   ; not-address: the reflections' lines below are the screen's own
        ret
colours: ds 256                                 ; stored by the build
setup_end:

        SAVEBIN "ikp_rom.bin",t_clear,rom_end-t_clear
        SAVEBIN "ikp_code.bin",code,code_end-code
        SAVEBIN "ikp_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

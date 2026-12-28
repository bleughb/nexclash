; Impossible Mission (Epyx / U.S. Gold 1985, 48K): the agent, the robots, the electricity and the pointer hand as hardware
; sprites over the game's own screen. Engine nexclash/impossible_mission.py, facts games/impossible_mission.md; every game
; address is a SITE_LOCAL_* name (docs/sites/impossible_mission.json).
; The game XORs each figure into the screen; that stays: every dot an XOR changes lies under a dot of the sprite's body, and the
; sprite's inside covers the furniture. Each hook only keeps what is drawn where (ready-made pictures, chosen by the source picture
; the game composes from) and shows it. No byte of the game's RAM is used beyond the patched instructions.
; Entries: free bytes of the 48K ROM (alt ROM image). The rest: a page of RAM at slot 0 with its own stack.
; Interrupts: every hook holds them off (the game's IM 2 handler reads the ROM, which is paged out inside a hook) and gives them
; back as they were; R is read before the DI, so a fall between the two shifts R by the handler's fetches (the game never reads R).
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_PAT  EQU 28                                  ; not-address: the pictures, pages 28-37: the agent's with outlines, his body alone, then the others
PG_STAT EQU PG_PAT + 8                          ; not-address: where the others begin (6144 bytes into it), loaded once by the set-up
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM, alt ROM image
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
PERPAGE EQU 8                                   ; not-address: the agent's pictures a page holds (eight patterns each, six used)
S_ZAP   EQU 0                                   ; not-address: sprite slots: electricity 0-8 (3 each, 3 of them)
S_DROID EQU 9                                   ; not-address: robots 9-20
S_AGENT EQU 21                                  ; not-address: the agent 21-26
S_HAND  EQU 27                                  ; not-address: the hand 27-30
SPRITES EQU 31                                  ; not-address: slots in use
P_AGENT EQU 0                                   ; not-address: pattern places: the agent 0-5 and 6-11
P_DROID EQU 12                                  ; not-address: 7 robot pictures x 4
P_ZAP   EQU 40                                  ; not-address: 4 electricity pictures x 3
P_HAND  EQU 52                                  ; not-address: the hand with 24 lines, then with 22
P_END   EQU 60                                  ; not-address: places in all
PLAYERS EQU 35                                  ; not-address: the agent's pictures
        DEFINE HLIB_IFF_FIXED_R                 ; both of its paths take the same instruction count
        INCLUDE "lib/hlib_speed.asm"
        INCLUDE "lib/hlib_iff.asm"

; what the original's R gets from a site to where the game goes on, less the hook's fetches (measured by the verifier)
D_DROID EQU 0x5D                                ; not-address: R
D_DOFF  EQU 0x5D                                ; not-address: R
D_DON   EQU 0x5D                                ; not-address: R
D_AGENT EQU 0x5D                                ; not-address: R
D_POSE  EQU 0x5C                                ; not-address: R
D_UP1   EQU 0x5B                                ; not-address: R
D_UP8   EQU 0x5C                                ; not-address: R
D_UP12  EQU 0x5C                                ; not-address: R
D_DN8   EQU 0x5C                                ; not-address: R
D_DCOMP EQU 0x5C                                ; not-address: R
D_DWIPE EQU 0x5C                                ; not-address: R
D_CLEAR EQU 0x5C                                ; not-address: R
D_CURT  EQU 0x5C                                ; not-address: R
D_REVEAL EQU 0x5D                               ; not-address: R
D_OVER  EQU 0x5C                                ; not-address: R
D_END   EQU 0x5C                                ; not-address: R
D_PAPER EQU 0x5C                                ; not-address: R
D_LIFT  EQU 0x5D                                ; not-address: R
D_ZAP   EQU 0x5C                                ; not-address: R
D_DIE   EQU 0x5D                                ; not-address: R
D_DEAD  EQU 0x5C                                ; not-address: R
D_HAND  EQU 0x5C                                ; not-address: R
D_HCOMP EQU 0x5C                                ; not-address: R

; =============================== entries, in the alt ROM image (slot 1) ===============================
; ein: the interrupts are held off before slot 0 is paged (the game's handler reads the ROM); eout gives them back, when they were
; on, after it is the ROM's again (EI takes hold after one instruction). Each entry: call ein / call hook / call eout / the game's
; own instruction. The hooks do not read the HL they are given. R is read after the DI: a fall before it shifts R by the
; handler's fetches, as it does in the original (the game never reads R).
        ORG ROM_ORG
ein:    ex (sp),hl                              ; HL = where the entry goes on, its place on the stack holds the game's HL
        push af
        HLIB_IFF_DI
        push af
        nextreg 0x50,PG_HOOK
        ld (v_sp),sp
        ld sp,HSTACK
        jp (hl)
eout:   pop hl                                  ; HL = where the entry goes on
        ld sp,(v_sp)
        pop af                                  ; P/V: the interrupts were on
        jp po,eout_di
        pop af
        ex (sp),hl
        ei
        nextreg 0x50,0xFF
        ret
eout_di: pop af
        ex (sp),hl
        nop                                     ; as many instructions as the other way
        nextreg 0x50,0xFF
        ret

t_droid:
        call ein
        call h_droid
        call eout
        jp SITE_LOCAL_DROID_DRAW
t_doff:
        call ein
        call h_doff
        call eout
        jp SITE_LOCAL_DROID_OFF
t_don:
        call ein
        call h_don
        call eout
        jp SITE_LOCAL_DROID_ON
t_agent:
        call ein
        call h_agent
        call eout
        jp SITE_LOCAL_AGENT_PLOT
t_pose:
        call ein
        call h_pose
        call eout
        ld hl,(SITE_LOCAL_VAR_BUF_NEW)
        ret
t_up1:
        call ein
        call h_up1
        call eout
        ld de,(SITE_LOCAL_VAR_BUF_NEW)
        ret
t_up8:
        call ein
        call h_up8
        call eout
        ld hl,(SITE_LOCAL_VAR_BUF_NEW)
        ret
t_up12:
        call ein
        call h_up12
        call eout
        ld hl,(SITE_LOCAL_VAR_BUF_NEW)
        ret
t_dn8:
        call ein
        call h_dn8
        call eout
        ld hl,(SITE_LOCAL_VAR_BUF_NEW)
        ret
t_dcomp:
        call ein
        call h_dcomp
        call eout
        ld a,(ix+0x0B)
        ret
t_dwipe:
        call ein
        call h_dwipe
        call eout
        ld hl,SITE_LOCAL_BUF_DROIDS
        ret
t_clear:
        call ein
        call h_clear
        call eout
        ld hl,0x4000                        ; not-address: the screen, the game's own operand
        ret
t_curtain:
        call ein
        call h_curtain
        call eout
        ld hl,SITE_LOCAL_CURTAIN_TOP
        ret
t_reveal:
        call ein
        call h_reveal
        call eout
        pop hl
        exx
        ret
t_over:
        call ein
        call h_over
        call eout
        ld hl,0x4000                        ; not-address: as above
        ret
t_end:
        call ein
        call h_end
        call eout
        ld hl,0x000A                        ; not-address: the game's own operand
        ret
t_paper:
        call ein
        call h_paper
        call eout
        ld (SITE_LOCAL_VAR_PAPER),a
        ret
t_lift:
        call ein
        call h_lift
        call eout
        jp SITE_LOCAL_CURTAIN_RUN
t_zap:
        call ein
        call h_zap
        call eout
        ld hl,SITE_LOCAL_PICS_ZAP
        ret
t_die:
        call ein
        call h_die
        call eout
        jp SITE_LOCAL_AGENT_HIDE
t_dead:
        call ein
        call h_dead
        call eout
        ld hl,SITE_LOCAL_BUF_AGENT
        ret
t_hand:
        call ein
        call h_hand
        call eout
        ld hl,(SITE_LOCAL_VAR_HAND_BUF)
        ret
t_hcomp:
        call ein
        call h_hcomp
        call eout
        ld a,(SITE_LOCAL_VAR_HAND_SHIFT)
        ret
rom_end:

; =============================== the hooks' page ===============================
        ORG 0x0000                              ; not-address: slot 0
; R: interrupts off: every hook is entered with interrupts held off (ein) until the ROM is back (eout)
HLIB_V_R EQU v_r
code:   INCLUDE "lib/hlib_r.asm"

        MACRO HOOK
        HLIB_R_IN
        HLIB_SPEED_IN v_speed
        push bc
        push de
        push hl
        push ix
        ENDM
        MACRO UNHOOK delta
        ld a,delta
        call hlib_r_set
        pop ix
        pop hl
        pop de
        pop bc
        HLIB_SPEED_OUT v_speed
        HLIB_R_OUT
        ret
        ENDM

; ---- DE = a screen address, A = the shift -> CF set: not on the screen; else (v_x) (v_y) = the sprite's place --------
; x = the byte's dot + shift - 1 (margin) + 32; y = the line - 1 + 32 + (v_dy, signed)
place:  ld c,a
        ld a,d
        sub 0x38                                ; not-address: from 0x38xx (a figure that begins above the screen)
        cp 0x58 - 0x38                          ; not-address: to the colours
        ccf
        ret c
        ld a,e
        and 0x1F
        add a,a
        add a,a
        add a,a
        ld l,a
        ld h,0
        ld a,c
        add a,31                                ; not-address: 32 for the sprites' origin less the margin
        ld c,a
        ld b,0
        add hl,bc
        ld (v_x),hl
        ld a,d
        and 7
        ld l,a
        ld a,e
        rrca
        rrca
        and 0x38
        or l
        ld l,a
        ld a,d
        and 0x18
        add a,a
        add a,a
        add a,a
        or l
        ld l,a
        ld h,0
        ld a,d
        cp 0x40                                 ; not-address: above the screen
        jr nc,pl1
        dec h
pl1:    ld a,(v_dy)
        add a,31                                ; not-address: as above
        ld c,a
        rla
        sbc a,a
        ld b,a
        add hl,bc
        ld (v_y),hl
        or a
        ret

; ---- A = first slot, B = columns, C = rows, D = first pattern place, E = colour block: at (v_x),(v_y), on show -------
block:  ld (v_slot),a
        ld a,e
        ld (v_pal),a
        ld a,(v_slot)
        call slotptr
        ld hl,(v_y)
        ld (v_cy),hl
bl_r:   push bc
        ld hl,(v_x)
        ld (v_cx),hl
bl_c:   ld a,(v_cx)
        ld (ix+0),a
        ld a,(v_cy)
        ld (ix+1),a
        ld a,(v_cx+1)
        and 1
        ld e,a
        ld a,(v_pal)
        or e
        ld (ix+2),a
        ld a,d
        srl a
        or 0xC0                                 ; on show, five bytes
        ld (ix+3),a
        ld a,d
        rrca
        and 0x80
        rrca                                    ; the half: bit 6
        or 0x80                                 ; four bits a dot
        ld e,a
        ld a,(v_cy+1)
        and 1
        or e
neg_msb: ld (ix+4),a
        inc d
        push de
        ld de,5
        add ix,de
        ld hl,(v_cx)
        ld de,16
        add hl,de
        ld (v_cx),hl
        pop de
        ld a,(v_slot)
        push bc
        call send
        pop bc
        ld a,(v_slot)
        inc a
        ld (v_slot),a
        djnz bl_c
        ld hl,(v_cy)
        ld bc,16
        add hl,bc
        ld (v_cy),hl
        pop bc
        dec c
        jr nz,bl_r
        ret

; A = slot -> IX = its five bytes
slotptr: push de
        ld l,a
        ld h,0
        ld e,l
        ld d,h
        add hl,hl
        add hl,hl
        add hl,de
        ld de,v_spr
        add hl,de
        push hl
        pop ix
        pop de
        ret

; A = slot: its five bytes (at IX - 5) to the sprite; under the curtain it is sent not on show
send:   nextreg 0x34,a
        ld a,(ix-5)
        nextreg 0x35,a
        ld a,(ix-4)
        nextreg 0x36,a
        ld a,(ix-3)
        nextreg 0x37,a
        ld a,(v_cur)
        or a
        ld a,(ix-2)
        jr z,se1
        and 0x7F
se1:    nextreg 0x38,a
        ld a,(ix-1)
        nextreg 0x39,a
        ret

; A = first slot, B = slots: not on show
off:    ld c,a
        call slotptr
of1:    res 7,(ix+3)
        ld de,5
        add ix,de
        ld a,c
        call send
        inc c
        djnz of1
        ret

; every slot again (the curtain went or came)
again:  xor a
        ld c,a
        call slotptr
ag1:    ld de,5
        add ix,de
        ld a,c
        call send
        inc c
        ld a,c
        cp SPRITES
        jr c,ag1
        ret

; ---- the agent ------------------------------------------------------------------------------------------------
; (v_buf) -> HL = that buffer's pose: picture (0xFF blank), shift, lines moved
posep:  ld a,(SITE_LOCAL_VAR_BUF_NEW + 1)
        cp high SITE_LOCAL_BUF_AGENT
        ld hl,v_pose
        ret z
        ld hl,v_pose + 3
        ret
h_pose: HOOK
        push ix
        pop de                                  ; DE = the source picture
        ld hl,t_players
        ld b,PLAYERS
po1:    ld a,(hl)
        inc hl
        cp e
        jr nz,po2
        ld a,(hl)
        cp d
        jr z,po3
po2:    inc hl
        djnz po1
        ld a,0xFF
        jr po4
po3:    ld a,PLAYERS
        sub b
po4:    ld b,a
        call posep
        ld (hl),b
        inc hl
        ld a,(SITE_LOCAL_VAR_SHIFT)
        ld (hl),a
        inc hl
        ld (hl),0
        UNHOOK D_POSE
h_up1:  HOOK
        ld a,-1
        jp mv
h_up8:  HOOK
        ld a,-8
        jp mv8
h_up12: HOOK
        ld a,-12
        jp mv12
h_dn8:  HOOK
        ld a,8
        call move
        UNHOOK D_DN8
mv:     call move
        UNHOOK D_UP1
mv8:    call move
        UNHOOK D_UP8
mv12:   call move
        UNHOOK D_UP12
move:   ld b,a
        call posep
        inc hl
        inc hl
neg_move: ld a,(hl)
        add a,b
        cp 33                                   ; not-address: moved out of the buffer: stays there
        jp m,mo1
        ld a,33
mo1:    ld (hl),a
        ret

; the draw: DE = the new place, the new buffer's pose; old place's XOR needs nothing from us
h_agent: HOOK
        ld a,(v_die)
        or a
neg_die: jp nz,ag_off
        call posep
        ld a,(hl)
        cp 0xFF
        jp z,ag_off
        ld c,a                                  ; C = the picture
        inc hl
        ld a,(hl)
        ld (v_shift),a
        inc hl
        ld a,(hl)                               ; the lines moved
        ld b,a
        add a,16
        ld (v_dy),a
        ld a,b                                  ; the lines of the picture's box that the buffer still holds
        or a
        ld a,34                                 ; not-address: 32 lines and the margin
        jp m,ag1p
        jr z,ag1p
        ld a,33
        sub b
ag1p:   ld (v_limit),a
        ld de,(SITE_LOCAL_VAR_PLACE_NEW)
        ld a,(v_shift)
        push bc
        call place
        pop bc
        jp c,ag_off
        ld a,(v_lift)                           ; the set: 0 with outlines, 1 the body alone (lift shaft)
neg_lift: and 1
        ld b,a                                  ; B = set, C = picture
        ld hl,(v_key)
        or a
        sbc hl,bc
        jr nz,ag2
        ld a,(v_limit)
        ld hl,v_keyl
        cp (hl)
        jr z,ag3
ag2:    ld (v_key),bc
        ld a,(v_limit)
        ld (v_keyl),a
        ld a,(v_half)
        xor 6                                   ; not-address: the other six places
        ld (v_half),a
        call upload
ag3:    ld a,(v_half)
        ld d,a
        ld e,0x00
        ld bc,0x0203                            ; not-address: 2 columns, 3 rows
        ld a,S_AGENT
        call block
        UNHOOK D_AGENT
ag_off: ld a,S_AGENT
        ld b,6
        call off
        UNHOOK D_AGENT

; picture C of set B into the six places from (v_half), cut below (v_limit) lines
upload: ld a,c
        bit 0,b
        jr z,up0
        add a,PLAYERS                           ; the body alone: the second set, behind the first
up0:    ld d,PG_PAT
up1:    cp PERPAGE
        jr c,up1a
        sub PERPAGE
        inc d
        jr up1
up1a:   ld e,a                                  ; E = the picture in the page
        ld a,d
        nextreg 0x51,a
        ld a,e
        add a,a
        add a,a                                 ; x 4 pages of 256: 1024 bytes a picture
        add a,high SLOT1
        ld h,a
        ld l,0
        ld a,(v_half)
        ld d,a                                  ; D = the place
        ld a,(v_limit)
        ld e,a                                  ; E = lines still shown
        ld a,3                                  ; not-address: rows of sprites
up2:    push af
        ld a,e
        cp 16
        jr c,up3
        ld a,16
up3:    ld (v_n),a                              ; lines of this row
        ld a,e
        sub 16
        jr nc,up4
        xor a
up4:    ld e,a
        call one
        call one
        pop af
        dec a
        jr nz,up2
        nextreg 0x51,0xFF
        ret
; one pattern to place D: (v_n) lines from HL, the rest empty; HL moves on a whole pattern
one:    ld a,d
        rrca
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        inc d
        ld a,(v_n)
        add a,a
        add a,a
        add a,a                                 ; bytes of picture (at most 128)
        ld b,a
        ld c,0x5B                               ; not-address: the pattern port
        or a
        jr z,on2
on1:    ld a,(hl)
        inc hl
        out (0x5B),a
        djnz on1
on2:    ld a,(v_n)
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,128
        sub b
        ret z
        ld b,a
        ld c,a
        ld a,l
        add a,c
        ld l,a
        jr nc,on3
        inc h
on3:    xor a
on4:    out (0x5B),a
        djnz on4
        ret

; ---- the robots -------------------------------------------------------------------------------------------------
; IX = the record -> C = its number 0-2
recno:  push ix
        pop hl
        ld de,SITE_LOCAL_DROIDS
        or a
        sbc hl,de
        ld a,l
        ld c,0
re1:    sub 24
        ret c
        inc c
        jr re1
h_droid: HOOK
        ld e,(ix+0)
        ld d,(ix+1)
        ld l,(ix+0x14)
        ld h,(ix+0x15)
        call droid
        UNHOOK D_DROID
h_don:  HOOK
        ld e,(ix+0)
        ld d,(ix+1)
        ld l,(ix+0x14)
        ld h,(ix+0x15)
        call droid
        UNHOOK D_DON
h_doff: HOOK
        call recno
        call droff
        UNHOOK D_DOFF
droff:  ld a,c
        add a,a
        add a,a
        add a,S_DROID
        ld b,4
        jp off
; DE = the new place, HL = its buffer
droid:  push de
        push hl
        call recno
        pop hl
        ld a,h                                  ; the buffer's number: (high - 0x81) x 2, + 1 for the second
        sub high SITE_LOCAL_BUF_DROIDS
        add a,a
        ld b,a
        ld a,l
        cp 0x48                                 ; not-address: the second buffer's low byte
        jr c,dr1
        inc b
dr1:    ld a,b
        cp 6
        jr nc,dr_no
        add a,a
        ld l,a
        ld h,0
        ld de,v_droid
        add hl,de
        ld a,(hl)
        cp 0xFF
        jr z,dr_no
        inc hl
        ld b,(hl)                               ; B = shift
        add a,a
        add a,a
        add a,P_DROID
        ld l,a                                  ; L = first place
        xor a
        ld (v_dy),a
        ld a,l
        pop de
        ld (v_first),a
        ld a,b
        push bc
        call place
        pop bc
        jr c,droff
        ld a,(v_first)
        ld d,a
        ld e,0x10                               ; not-address: the second colour block
        ld a,c
        add a,a
        add a,a
        add a,S_DROID
        ld bc,0x0202                            ; not-address: 2 x 2
        jp block
dr_no:  pop de
        jr droff

; a picture is put into a buffer: DE = the buffer, IY = the picture, shift (IX+11)
h_dcomp: HOOK
        ld a,d
        sub high SITE_LOCAL_BUF_DROIDS
        add a,a
        ld b,a
        ld a,e
        cp 0x48                                 ; not-address: the second buffer's low byte
        jr c,dc1
        inc b
dc1:    ld a,b
        cp 6
        jr nc,dc_x
        add a,a
        ld e,a
        ld d,0
        ld hl,v_droid
        add hl,de
        ex de,hl                                ; DE = its entry
        push iy
        pop hl
        ld bc,-SITE_LOCAL_PICS_DROID
        add hl,bc
        ld b,0
dc2:    ld a,h
        or a
        jr nz,dc3
        ld a,l
        cp 0x60                                 ; not-address: bytes of a robot picture
        jr c,dc4
dc3:    ld a,l
        sub 0x60                                ; not-address: as above
        ld l,a
        ld a,h
        sbc a,0
        ld h,a
        inc b
        ld a,b
        cp 7
        jr c,dc2
        ld b,0xFF
dc4:    ld a,b
        ld (de),a
        inc de
        ld a,(ix+0x0B)
        ld (de),a
dc_x:   UNHOOK D_DCOMP

h_dwipe: HOOK
neg_wipe: call dblank
        ld a,S_DROID
        ld b,12
        call off
        UNHOOK D_DWIPE
dblank: ld hl,v_droid
        ld b,12
db1:    ld (hl),0xFF
        inc hl
        djnz db1
        ret

; ---- the screen goes: wipe, curtain, the end --------------------------------------------------------------------
h_clear: HOOK
neg_clear: call gone
        UNHOOK D_CLEAR
gone:   xor a
        ld (v_zap+3),a
        ld (v_zap+7),a
        ld (v_zap+11),a
        ld b,SPRITES
        jp off
h_curtain: HOOK
        ld a,1
neg_cur: ld (v_cur),a
        call again
        UNHOOK D_CURT
h_reveal: HOOK
        xor a
        ld (v_cur),a
        call again
        UNHOOK D_REVEAL
h_over: HOOK
        call gone
        UNHOOK D_OVER
h_end:  HOOK
neg_end: call gone
        UNHOOK D_END

; ---- the room's paper: the inside and the outline of the black figures ------------------------------------------
h_paper: HOOK
        xor a
        ld (v_lift),a                           ; a room is painted: not the lift shaft
        ld a,(v_follow)
        or a
        jr z,pa_x
        ld hl,(v_sp)                            ; the colour byte: A as the entry saved it
        inc hl
        inc hl
        inc hl
        ld b,(hl)
        ld a,b
        rrca
        rrca
        rrca
        and 7                                   ; the paper
        bit 6,b
        jr z,pa1
        or 8
pa1:    ld e,a
        ld d,0
        ld hl,v_inks
        add hl,de
        ld a,(hl)
        ld e,a                                  ; E = the colour
        nextreg 0x43,0x20                       ; the sprites' first palette
        ld c,2                                  ; entries 2 and 3 of blocks 0-2
        ld b,3
pa2:    ld a,c
        nextreg 0x40,a
        ld a,e
        nextreg 0x41,a
        nextreg 0x41,a
        ld a,c
        add a,16
        ld c,a
        djnz pa2
        nextreg 0x43,0x00
pa_x:   UNHOOK D_PAPER

h_lift: HOOK
        ld a,1
        ld (v_lift),a
        UNHOOK D_LIFT

; ---- the electricity: XORed twice by the same code, so each call takes it off or puts it on ------------------------
h_zap:  HOOK
        ld (v_de),de
        ld a,(ix+0x12)
        ld c,a                                  ; C = the phase
        ld de,(v_de)
        ld hl,v_zap
        ld b,0                                  ; B = the entry
za1:    ld a,(hl)
        inc hl
        cp e
        jr nz,za2
        ld a,(hl)
        cp d
        jr nz,za2
        inc hl
        ld a,(hl)
        cp c
        jr nz,za3
        inc hl
        ld a,(hl)
        or a
        jr z,za4
neg_ztog: ld (hl),0                             ; the same again: taken off
        ld a,b
        add a,a
        add a,b
        ld b,3
        call off
        UNHOOK D_ZAP
za2:    inc hl
        inc hl
        jr za5
za3:    inc hl
za4:    nop
za5:    inc hl
        inc b
        ld a,b
        cp 3
        jr c,za1
        ld hl,v_zap+3                           ; not there: a free entry
        ld b,0
za6:    ld a,(hl)
        or a
        jr z,za7
        ld de,4
        add hl,de
        inc b
        ld a,b
        cp 3
        jr c,za6
        jr za_x
za7:    ld (hl),1
        dec hl
        ld (hl),c
        dec hl
        ld de,(v_de)
        ld (hl),d
        dec hl
        ld (hl),e
        push bc
        xor a
        ld (v_dy),a
        call place                              ; A = 0: no shift
        pop bc
        jr c,za_x
        ld a,c
        add a,a
        add a,c
        add a,P_ZAP
        ld d,a
        ld e,0x20                               ; not-address: the third colour block
        ld a,b
        add a,a
        add a,b
        ld bc,0x0301                            ; not-address: 3 x 1
        call block
za_x:   UNHOOK D_ZAP

; ---- death: the buffer is eaten by random bytes: the game's own dots show it; afterwards both buffers are blank ------
h_die:  HOOK
neg_die2: ld a,1
        ld (v_die),a
        ld a,S_AGENT
        ld b,6
        call off
        UNHOOK D_DIE
h_dead: HOOK
        xor a
        ld (v_die),a
neg_dead: call blank
        ld a,S_AGENT
        ld b,6
        call off
        UNHOOK D_DEAD
blank:  ld a,0xFF
        ld (v_pose),a
        ld (v_pose+3),a
        ret

; ---- the pointer hand ---------------------------------------------------------------------------------------------
hbuf:   ld a,(SITE_LOCAL_VAR_HAND_BUF)                ; -> HL = the buffer's shift
        cp 0xB0                                 ; not-address: low byte of the second buffer
        ld hl,v_hcomp
        ret nz
        inc hl
        ret
h_hcomp: HOOK
        call hbuf
        ld a,(SITE_LOCAL_VAR_HAND_SHIFT)
        ld (hl),a
        UNHOOK D_HCOMP
h_hand: HOOK
        call hbuf
        ld a,(hl)
        cp 0xFF
        jr z,ha_off
        ld (v_shift),a
        xor a
        ld (v_dy),a
        ld de,(SITE_LOCAL_VAR_HAND_NEW)
        ld a,(v_shift)
        call place
        jr c,ha_off
        ld a,(SITE_LOCAL_VAR_HAND_LINES)
        cp 24
        ld d,P_HAND
        jr z,ha1
        ld d,P_HAND + 4
ha1:    ld e,0x30                               ; not-address: the fourth colour block
        ld bc,0x0202                            ; not-address: 2 x 2
        ld a,S_HAND
        call block
        UNHOOK D_HAND
ha_off: ld a,S_HAND
        ld b,4
        call off
        UNHOOK D_HAND

; ---- data ---------------------------------------------------------------------------------------------------------
v_sp:   dw 0
v_speed: db 0
v_r:    ds 4
v_de:   dw 0
v_x:    dw 0
v_y:    dw 0
v_cx:   dw 0
v_cy:   dw 0
v_dy:   db 0
v_shift: db 0
v_slot: db 0
v_pal:  db 0
v_n:    db 0
v_first: db 0
v_limit: db 34
v_half: db P_AGENT
v_key:  dw 0xFFFF
v_keyl: db 0
v_cur:  db 0
v_lift: db 0
v_die:  db 0
v_follow: db 1                                  ; 0: the paper does not colour the figures (the paint file)
v_inks: ds 16                                   ; put in by the build
v_pose: db 0xFF,0,0, 0xFF,0,0                   ; each agent buffer: picture, shift, lines moved
v_droid: ds 12, 0xFF                            ; each robot buffer: picture, shift
v_hcomp: db 0xFF,0xFF                           ; each hand buffer: shift
v_zap:  ds 12, 0                                ; 3 arcs: place, phase, on
v_spr:  ds SPRITES * 5, 0
t_players: ds PLAYERS * 2                       ; the agent's source pictures (put in by the build)
        ds 96
HSTACK:
code_end:
        ASSERT code_end <= 0x2000

; =============================== set-up, run once by the loader stub =============================================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x01                       ; sprites on, over the screen
        nextreg 0x4B,0x00                       ; four-bit sprites: nibble 0 is transparent
        nextreg 0x43,0x20                       ; the sprites' first palette
        nextreg 0x40,0x00
        ld hl,s_colours
        ld b,64                                 ; four blocks of sixteen
s1:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz s1
        nextreg 0x43,0x00
        ld b,SPRITES
        xor a
s2:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz s2
        ld bc,HW_PORT_SPRITE_SLOT
        ld a,P_DROID / 2
        out (c),a
        nextreg 0x51,PG_STAT
        ld hl,SLOT1 + 6144                      ; not-address: behind the agent's seventy pictures
        ld e,16                                 ; patterns left in this page
        call s3
        nextreg 0x51,PG_STAT + 1
        ld hl,SLOT1
        ld e,P_END - P_DROID - 16
        call s3
        jr s5
s3:     ld b,128
s4:     ld a,(hl)
        inc hl
        out (0x5B),a
        djnz s4
        dec e
        jr nz,s3
        ret
s5:
        nextreg 0x51,0xFF
        ret
s_colours: ds 64
setup_end:

        SAVEBIN "impossible_mission_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "impossible_mission_code.bin",0x0000,code_end
        SAVEBIN "impossible_mission_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

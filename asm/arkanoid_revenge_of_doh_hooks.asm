; Arkanoid - Revenge of Doh (Imagine 1988, 128K) - bat, spare bats, balls, creatures, capsules, lasers and sliding bricks as hardware
; sprites (games/arkanoid_revenge_of_doh.md). Every game address is a SITE_* name (docs/sites/); hardware values are HW_*.
; Every pass the game draws the whole field again and its figures on top of it, through three plotters with mask and data.
; The figures' pictures are empty in the build (mask 255, data 0), so the plotters keep their time, their count of
; instructions (the game times its tune with R) and change nothing. Each CALL of a plotter goes through a gate:
; - the figure's place and picture are kept; its sprite goes half the way there at once, the other half behind the wait of
;   the next pass: a step every two frames becomes two half steps;
; - the bat is the last figure of every pass: what was not drawn since the last bat goes off there;
; - a sprite's attributes change only while the beam is off its old and new lines; what the beam holds up is tried again at the
;   next figure, and at the bat until it is done.
; The hooks run in a page of their own at 0xA000-0xBFFF, mapped inside the hooks only (the interrupt never touches that slot);
; the gate stands in the start-up code, which runs once, before this build's start. The patterns hold 19 creature poses
; at a time; another pose comes from two pages of their own when a creature first needs it.

        DEVICE ZXSPECTRUMNEXT

PAGE    EQU 21          ; not-address: the hook page: the upper half of the loader stub's bank
GPAGE   EQU 5           ; not-address: the game's page in that slot
CPAGE   EQU 24          ; not-address: the creatures' patterns: two pages, then the other figures'
SPAGE   EQU 11          ; not-address: the game's page in slot 3, where they are read
CWIN    EQU 0x6000      ; not-address: that slot
KEPT    EQU 0x1F00      ; not-address: the last 256 bytes of the other figures' page: a copy of the game's 0x5B00-0x5BFF
SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
CLIP_X0 EQU 64          ; not-address: the first column a figure is seen in
HOOKS   EQU 0xA000      ; not-address: where the hooks run
ATTRP   EQU 0x57        ; not-address: the sprite attribute port
PATP    EQU 0x5B        ; not-address: the sprite pattern port
; patterns
NPOSE   EQU 19          ; not-address: creature poses held at a time, 4 patterns each: six creatures need two each at most
P_STAT  EQU 4*NPOSE     ; the others
P_BALL  EQU P_STAT
P_LASER EQU P_BALL+1
P_BRICK EQU P_LASER+1
P_CAPS  EQU P_BRICK+2
P_BAT   EQU P_CAPS+13
P_SPARE EQU P_BAT+30
P_BALL2 EQU P_SPARE+1
NSTAT   EQU 49          ; not-address: 1 + 1 + 2 + 13 + 10 x 3 + 1 + 1
P_CLIP  EQU 4*NPOSE+NSTAT       ; the three patterns left: a ball cut off at the boss's face
NCLIP   EQU 3           ; not-address
; the boss's face as the game copies it over the field: x 120-199, lines 40-87 (line + 32: 72-119)
FACE_X0 EQU 120         ; not-address
FACE_X1 EQU 200         ; not-address
FACE_C0 EQU 72          ; not-address
FACE_C1 EQU 120         ; not-address
; figures, in the original's drawing order
F_BRICK EQU 0
F_LASER EQU 8
F_CREAT EQU 20
F_BALL  EQU 26
F_CAPS  EQU 42
F_SPARE EQU 44
F_BATC  EQU 54
F_BATT  EQU 55
F_BAT   EQU 58
NFIG    EQU 59
SIZE    EQU 16          ; not-address: bytes a figure
; a figure: +0 bit 0 drawn since the last bat, bit 1 on the screen, bit 2 waiting for the beam; wanted: +1 x, +2 line + 32, +3 pattern;
; next to show: +4 x, +5 line, +6 pattern, +7 1: shown; on the screen: +8 x, +9 line, +10 pattern; +11 sprite, +12 layout, +13 palette

        INCLUDE "lib/hlib_speed.asm"
HLIB_V_PACE EQU v_pace
HLIB_PACE_NL EQU 311    ; not-address: lines a frame, 128K timing
        DEFINE HLIB_PACE_LEAN

        ORG SITE_LOCAL_START_ONCE
gate:   nextreg 0x55,PAGE       ; not-address: MMU slot 5
        jp h_gate
gate2:  nextreg 0x55,PAGE       ; not-address
        jp h_caps
x_ret:  nextreg 0x55,GPAGE      ; not-address
x_rts:  ret
area_end:

        ORG HOOKS
steps:  db 0                    ; 1: the original's steps, no half steps (an option of the build)
; the creatures: a pose's palette, and the place among the patterns that holds it (255: none); a place's pose
        ALIGN 256
palof:  db 0x30,0x30,0x30,0x30, 0x40,0x40,0x40,0x40,0x40,0x40, 0x50,0x50,0x50,0x50,0x50,0x50,0x50,0x50
        db 0x60,0x60,0x60,0x60,0x60,0x60,0x60,0x60, 0x70
        ALIGN 32
holds:  block 27,0xFF
        ALIGN 32
posed:  block NPOSE,0xFF
v_next: db 0

        MACRO PLACE             ; the hook's saved registers: +0 IY, +2 IX, +4 L H, +6 E D, +8 C B, +10 F A, +12 the return address
        ld iy,0
        add iy,sp
        ENDM

h_caps: call enter
        PLACE
        ld a,(iy+12)            ; called twice: the first returns to 0x8912
        cp low SITE_LOCAL_CAPSULE_SECOND
        ld ix,figs+SIZE*F_CAPS
        jr z,.a
        ld ix,figs+SIZE*(F_CAPS+1)
.a:     ld l,(iy+4)             ; HL = picture, DE = screen address
        ld h,(iy+5)
        ld de,SITE_LOCAL_GFX_CAPSULES
        or a
        sbc hl,de
        ld a,P_CAPS             ; 44 bytes a picture
        ld de,44                ; not-address
.k:     or a
        sbc hl,de
        jr c,.n
        inc a
        jr .k
.n:     ld (v_pat),a
        call place
        ld a,b
        dec a                   ; 1 pixel for the outline
        ld b,a
        dec c
        call put
        ld hl,SITE_LOCAL_PLOTTER_TWO
        jr leave

h_gate: call enter
        PLACE
        ld hl,leave
        push hl                 ; every hook returns there, HL = where the game goes on
        ld a,(iy+12)            ; the return address names the place
        cp low (SITE_LOCAL_DRAW_BALL+3)
        jp z,h_ball
        cp low (SITE_LOCAL_DRAW_CREATURE+3)
        jp z,h_creat
        cp low (SITE_LOCAL_DRAW_MAIN_BAT+3)
        jp z,h_bat
        cp low (SITE_LOCAL_PASS_TOP+3)
        jp z,h_top
        cp low (SITE_LOCAL_DRAW_LASER+3)
        jp z,h_laser
        cp low (SITE_LOCAL_DRAW_PLAIN_BRICK+3)
        jp z,h_brick
        cp low (SITE_LOCAL_DRAW_BRICK_SHIFTED+3)
        jp z,h_brick3
        cp low (SITE_LOCAL_DRAW_SPARE+3)
        jp z,h_spare
        cp low (SITE_LOCAL_DRAW_BAT_TRAIL+3)
        jp z,h_trail
        cp low (SITE_LOCAL_DRAW_BAT_CHANGING+3)
        jp z,h_batc
        cp low (SITE_LOCAL_BAT_SHAPE+3)
        jp z,h_shape
        cp low (SITE_LOCAL_LIFE_WAIT+3)
        jp z,h_life
        jp h_clear
; every register kept, R given back: the original's instructions plus nothing
leave:  ld (v_to),hl
        HLIB_SPEED_OUT_A v_spd
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ld a,(v_r)
        sub 18                  ; not-address: the gate's own fetches
        and 0x7F
        ld r,a
        pop af
        push hl
        ld hl,(v_to)
        ex (sp),hl
        jp x_ret
; enter: the registers on the stack as PLACE says, 28 MHz
enter:  ld (v_hl),hl
        pop hl
        ld (v_back),hl
        push af
        ld a,r
        ld (v_r),a
        push bc
        push de
        ld hl,(v_hl)
        push hl
        push ix
        push iy
        HLIB_SPEED_IN_ABC v_spd
        ld hl,(v_back)
        jp (hl)

; ---- the figures ----
h_ball: ld a,(iy+16)            ; the record, 6 bytes each
        ld ix,figs+SIZE*F_BALL
        call by6
        call place
        ld l,(iy+4)
        ld h,(iy+5)
        ld de,SITE_LOCAL_GFX_BALL+36    ; its shifts, 36 bytes each
        or a
        sbc hl,de
        ld de,36                ; not-address
.k:     or a
        sbc hl,de
        jr c,.n
        inc b
        jr .k
.n:     dec b
        dec c
        ld a,(SITE_LOCAL_BALL_STATE)
        bit 6,a                 ; the ball that goes through bricks has a picture of its own
        ld a,P_BALL
        jr z,.b
        ld a,P_BALL2
.b:     ld (v_pat),a
        call put
        ld hl,SITE_LOCAL_PLOTTER_TWO
        ret
h_laser: ld a,(iy+14)
        sub low SITE_LOCAL_LASER_TABLE
        ld ix,figs+SIZE*F_LASER
        call by6
        call place
        ld l,(iy+4)
        ld h,(iy+5)
        ld de,SITE_LOCAL_GFX_LASERS
        or a
        sbc hl,de
        ld de,60                ; not-address: bytes a shift
.k:     or a
        sbc hl,de
        jr c,.n
        inc b
        inc b
        jr .k
.n:     ld a,P_LASER
        ld (v_pat),a
        call put
        ld hl,SITE_PLOTTER_ENTRY
        ret
h_brick: call place
        ld a,(iy+4)
        cp low SITE_LOCAL_GFX_BRICKS
        ld a,P_BRICK
        jr z,.p
        inc a
.p:     ld (v_pat),a
        call brick
        ld hl,SITE_LOCAL_PLOTTER_TWO
        ret
h_brick3: call place
        ld l,(iy+4)
        ld h,(iy+5)
        ld de,SITE_LOCAL_GFX_BRICKS
        or a
        sbc hl,de               ; a kind: 176 bytes: shifts at 32, 80, 128
        ld c,P_BRICK
        ld de,176               ; not-address
        or a
        sbc hl,de
        inc c
        jr nc,.o
        add hl,de
        dec c
.o:     ld a,l
        inc b
        inc b
        sub 80                  ; not-address
        jr c,.p
        inc b
        inc b
        sub 48                  ; not-address
        jr c,.p
        inc b
        inc b
.p:     ld a,c
        ld (v_pat),a
        push bc
        call place
        ld a,c
        pop bc
        ld c,a
        call brick
        ld hl,SITE_PLOTTER_ENTRY
        ret
brick:  ld a,(iy+2)             ; the record, 3 bytes
        sub low SITE_LOCAL_BRICK_TABLE
        ld ix,figs+SIZE*F_BRICK
        ld de,SIZE
.k:     sub 3
        jp c,put
        add ix,de
        jr .k
; the creature: picture (HL - first) / 114: the pose and its shift by 0, 2, 4, 6
h_creat: ld l,(iy+4)
        ld h,(iy+5)
        ld de,SITE_LOCAL_GFX_CREATURES
        or a
        sbc hl,de
        ld a,0
        ld de,114*64            ; not-address: bytes a picture
        ld b,7
.d:     or a
        sbc hl,de
        jr nc,.y
        add hl,de
.y:     ccf
        rla
        srl d
        rr e
        djnz .d
        ld (v_num),a
        cp 108                  ; not-address: the burst's pictures: they stay on the ULA
        jr nc,cr_out
        rrca
        rrca
        and 0x3F
        ld c,a                  ; the pose
        ld h,high palof
        ld l,a
        ld a,(hl)
        ld (v_fpal),a
        ld a,low holds
        add a,c
        ld l,a
        ld a,(hl)
        cp 0xFF
neg_family:
        call z,load
        add a,a
        add a,a
        ld (v_pat),a
        ld a,(iy+14)            ; its record, 10 bytes
        sub low SITE_FIGURE_TABLE
        ld ix,figs+SIZE*F_CREAT
        ld de,SIZE
.r:     sub 10                  ; not-address
        jr c,.f
        add ix,de
        jr .r
.f:     ld a,(v_fpal)
        ld (ix+13),a
        call place
        ld a,(v_num)
        and 3
        add a,a
        add a,b
        dec a
        ld b,a
        dec c
        call put
cr_out: ld hl,SITE_PLOTTER_ENTRY
        ret
; load: C = a pose no place holds -> A = the place it has now: the next one round that no creature shows or waits to show
load:   ld a,(v_next)
        inc a
        cp NPOSE
        jr c,.w
        xor a
.w:     ld (v_next),a
        ld e,a
        ld ix,figs+SIZE*F_CREAT
        ld b,6                  ; not-address
.u:     ld a,(ix+0)
        and 6
        jr z,.f
        ld a,(ix+10)
        call .same
        jr z,load
        ld a,(ix+6)
        call .same
        jr z,load
        ld a,(ix+3)
        call .same
        jr z,load
.f:     push de
        ld de,SIZE
        add ix,de
        pop de
        djnz .u
        ld a,low posed
        add a,e
        ld l,a
        ld h,high posed
        ld a,(hl)
        ld (hl),c
        cp 0xFF
        jr z,.n
        add a,low holds         ; the pose that stood there is gone
        ld l,a
        ld (hl),0xFF
.n:     ld a,low holds
        add a,c
        ld l,a
        ld (hl),e
        ld a,c                  ; its patterns: 512 bytes a pose, 16 poses a page
        rlca
        rlca
        rlca
        rlca
        and 1
        add a,CPAGE
        nextreg 0x53,a          ; not-address: MMU slot 3
        ld a,c
        and 15
        add a,a
        add a,high CWIN
        ld h,a
        ld l,0
        ld a,e
        add a,a
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld bc,PATP
        otir                    ; B = 0: 256 bytes
        otir
        nextreg 0x53,SPAGE      ; not-address
        ld a,e
        ret
.same:  rrca
        rrca
        and 0x3F
        cp e
        ret
; the bats: A = x, always line 176
h_batc: ld ix,figs+SIZE*F_BATC
        call bat
        jr batto
h_trail: exx
        ld a,b
        exx
        ld ix,figs+SIZE*(F_BATT+3)
        ld de,-SIZE
.k:     add ix,de
        dec a
        jr nz,.k
        call bat
batto:  ld hl,SITE_LOCAL_PLOTTER_BAT
        ret
h_bat:  ld ix,figs+SIZE*F_BAT
        call bat
        ld a,(iy+14)            ; a new round's last bat comes on a field that stands: nothing goes off
        cp low (SITE_LOCAL_ROUND_BAT+3)
        push af
        call nz,flush
        pop af
        call z,finish
        jr batto
bat:    ld b,(iy+11)
        dec b
        ld c,176+32-1           ; not-address: its line
        ld a,(v_shape)
        ld e,a
        add a,a
        add a,e
        add a,P_BAT
        ld (v_pat),a
        jp put
; a spare bat: 16 pixels each from column 9 on, line 186: in front of the capsules that fall behind them
h_spare: ld a,(iy+6)
        sub low 0x52E9          ; not-address: the first one's screen address
        srl a
        cp F_BATC-F_SPARE
        jr nc,.x
        ld ix,figs+SIZE*F_SPARE
        ld de,SIZE
        or a
.k:     jr z,.p
        add ix,de
        dec a
        jr .k
.p:     ld a,P_SPARE
        ld (v_pat),a
        call place
        call put
.x:     ld hl,SITE_LOCAL_PLOTTER_TWO
        ret
; ---- not figures ----
; the bat's shape: LD C,A / LD B,0 done here
h_shape: ld a,(iy+11)
        ld (v_shape),a
        ld (iy+8),a
        ld (iy+9),0
        ld hl,x_rts
        ret
; a pass begins: the second half steps; LD DE,score done here
h_top:  ld (iy+6),low SITE_LOCAL_SCORE
        ld (iy+7),high SITE_LOCAL_SCORE
        ld hl,v_r               ; one instruction there, two at the others
        dec (hl)
        ld ix,figs
        ld b,NFIG
.f:     bit 1,(ix+0)
        jr z,.n
        ld a,(ix+1)
        cp (ix+8)
        jr nz,.g
        ld a,(ix+2)
        cp (ix+9)
        jr z,.n
.g:     ld a,(ix+1)
        ld (ix+4),a
        ld a,(ix+2)
        ld (ix+5),a
        set 2,(ix+0)
        push bc
        call show
        pop bc
.n:     ld de,SIZE
        add ix,de
        djnz .f
        ld hl,x_rts
        ret
; a lost life: the field stands with no figure
h_life: call flush
        ld hl,SITE_LOCAL_WAIT_FRAMES
        ret
; the screen's clear, by thirds: the figures of a third go as it is cleared; back behind the game's own LDIR
h_clear: xor a
        ld (v_num),a
        ld hl,HW_SCREEN
        ld (hl),a
.t:     push hl
        ld ix,figs
        ld b,NFIG
.f:     bit 1,(ix+0)
        jr z,.n
        ld a,(ix+9)
        sub 32
        jr nc,.u
        xor a                   ; above the screen
.u:     rlca
        rlca
        and 3
        ld hl,v_num
        cp (hl)
        jr nz,.n
        push bc
        call off
        call wait
        pop bc
.n:     ld de,SIZE
        add ix,de
        djnz .f
        pop hl
        HLIB_SPEED_OUT_A v_spd  ; the clear in the original's time
        ld d,h
        ld e,l
        inc de
        ld bc,0x800             ; not-address: a third
        ldir
        nextreg 0x07,3
        ld a,(v_num)
        inc a
        ld (v_num),a
        cp 3
        jr nz,.t
        ld (iy+4),l             ; HL = the colours, DE one on, BC 0
        ld (iy+5),h
        ld (iy+6),e
        ld (iy+7),d
        ld (iy+8),0
        ld (iy+9),0
        ld (iy+12),low SITE_LOCAL_CLEAR_COLOURS
        ld (iy+13),high SITE_LOCAL_CLEAR_COLOURS
        ld hl,x_rts
        ret

; ---- shared ----
; by6: A = 6 x a figure's number (+ less than 6): IX on by it
by6:    ld de,SIZE
.k:     sub 6
        ret c
        add ix,de
        jr .k
; place: the screen address in the hook's DE -> B = x of its byte, C = its line + 32 (above the screen: less than 32)
place:  ld a,(iy+6)
        and 0x1F
        add a,a
        add a,a
        add a,a
        ld b,a
        ld a,(iy+7)
        and 7
        ld c,a
        ld a,(iy+6)
        and 0xE0
        rrca
        rrca
        or c
        ld c,a
        ld a,(iy+7)
        and 0x18
        rlca
        rlca
        rlca
        or c
        add a,32
        ld c,a
        ret
; put: IX = a figure, B = x, C = line + 32, (v_pat): wanted there; to be shown half way from where it was wanted before
put:    ld d,b
        ld e,c
        ld a,(steps)
        or a
        jr nz,.no
        bit 1,(ix+0)
        jr z,.no
        ld a,b
        sub (ix+1)
        ld h,a
        add a,16
        cp 33
        jr nc,.no               ; more than 16 pixels: another figure, not a step
        ld a,c
        sub (ix+2)
        ld l,a
        add a,16
        cp 33
        jr nc,.no
        sra h
        ld a,b
        sub h
        ld d,a
        sra l
        ld a,c
        sub l
        ld e,a
.no:    ld (ix+1),b
        ld (ix+2),c
        ld (ix+4),d
        ld (ix+5),e
        ld a,(v_pat)
        ld (ix+3),a
        ld (ix+6),a
neg_put:
        ld (ix+7),1
        ld a,(ix+0)
        or 5
        ld (ix+0),a
; show: IX = a figure that waits: its sprites, if the beam is off them. Z: done
show:   call beam
        ret c
        call face
        ld hl,(v_slot)
        ld a,h
        or l
        jr z,attrs
        call beam               ; cutting the picture took some lines: the beam again
        ret c
        jr attrs
; write: the attributes
write:  call face
attrs:  ld a,(ix+11)
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,ATTRP
        ld a,(ix+12)
        add a,a
        add a,low layouts
        ld l,a
        ld h,high layouts
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a                  ; the layout: x, y, pattern of each sprite
.s:     ld a,(hl)
        inc a
        jr z,.e
        ld a,(ix+4)
        add a,(hl)
        ld e,0
        rl e
        add a,32
        jr nc,.x
        inc e
.x:     out (c),a
        inc hl
        ld a,(ix+5)
        add a,(hl)
        out (c),a
        inc hl
        ld a,e
        or (ix+13)
        out (c),a
        ld a,(v_eff)
        add a,(hl)
        inc hl
        ld e,a
        srl a
        or 0x40                 ; a fifth byte follows
        ld d,a
        ld a,(ix+7)
        or a
        jr z,.h
        set 7,d
.h:     out (c),d
        ld a,e
        rrca
        rrca
        and 0x40
        or 0x80                 ; 4-bit, N6
        out (c),a
        jr .s
.e:     ld a,(ix+4)
        ld (ix+8),a
        ld a,(ix+5)
        ld (ix+9),a
        ld a,(ix+6)
        ld (ix+10),a
        ld a,(ix+0)
        and 1
        ld b,a
        ld a,(ix+7)
        add a,a                 ; on the screen; no longer waiting
        or b
        ld (ix+0),a
; the slot the figure showed till now is free; the one it shows now is its own
        call isball
        jr nz,.d
        push ix
        pop de
        ld hl,own
        ld b,NCLIP
.f:     ld a,(hl)
        inc hl
        cp e
        jr nz,.n
        ld a,(hl)
        cp d
        jr nz,.n
        ld (hl),0
        dec hl
        ld (hl),0
        inc hl
.n:     inc hl
        djnz .f
        ld hl,(v_slot)
        ld a,h
        or l
        jr z,.d
        ld (hl),e
        inc hl
        ld (hl),d
.d:     xor a
        ret
; face: IX = a figure about to be written -> (v_eff): the pattern to show, (v_slot): the slot entry it takes (0: none). In a
; boss round the game copies the boss's face over the balls after it has drawn them: a ball under the face is shown with a copy of
; its picture cut off at the face's edge, in a pattern no sprite shows. Every other figure: its own pattern. Nothing is taken
; until the attributes are written.
face:   ld a,(ix+6)
        ld (v_eff),a
        ld hl,0
        ld (v_slot),hl
neg_face:
        call isball
        ret nz
        ld a,(ix+7)
        or a
        ret z                   ; hidden
        ld a,(SITE_LOCAL_BOSS_FLAG)
        dec a
        ret nz
        ld a,(ix+4)             ; its box, 16 x 16, against the face's
        cp FACE_X0-15
        ret c
        cp FACE_X1
        ret nc
        ld a,(ix+5)
        cp FACE_C0-15
        ret c
        cp FACE_C1
        ret nc
        ld hl,own               ; a slot no figure holds
        ld b,NCLIP
.s:     ld a,(hl)
        inc hl
        or (hl)
        inc hl
        jr z,.got
        djnz .s
        ret                     ; none (more than two balls under the face at once): the whole ball
.got:   dec hl
        dec hl
        ld (v_slot),hl
        ld a,NCLIP
        sub b
        add a,P_CLIP
        ld (v_eff),a
        jp cut
; isball: Z: IX is a ball
isball: push ix
        pop hl
        ld de,-(figs+SIZE*F_BALL)
        add hl,de               ; HL = IX - the first ball: before it, HL is large too
        ld de,-(SIZE*(F_CAPS-F_BALL))
        add hl,de               ; carry: not among the balls
        jr c,.no
        xor a
        ret
.no:    or 1
        ret
; cut: the ball's picture (a copy of both in this page, taken at the start), its pixels inside the face taken out, to the
; pattern (v_eff)
cut:    ld hl,balls
        ld a,(ix+6)
        cp P_BALL2
        jr nz,.one
        ld hl,balls+128
.one:   ld de,cutbuf
        ld bc,128
        ldir
        ld hl,cutbuf            ; rows of 8 bytes, 2 pixels a byte, the left one high
        ld c,(ix+5)             ; C = the row's line + 32
.row:   ld a,c
        cp FACE_C0
        jr c,.skip
        cp FACE_C1
        jr nc,.skip
        ld d,(ix+4)             ; D = the pixel's x
        ld b,8
.byte:  ld a,d
        call inx
        jr nc,.r
        ld a,(hl)
        and 0x0F
        ld (hl),a
.r:     inc d
        ld a,d
        call inx
        jr nc,.n
        ld a,(hl)
        and 0xF0
        ld (hl),a
.n:     inc d
        inc hl
        djnz .byte
        jr .next
.skip:  ld de,8
        add hl,de
.next:  inc c
        ld a,c
        sub (ix+5)
        cp 16
        jr c,.row
        ld a,(v_eff)            ; 4-bit pattern N: slot N / 2, its upper half for an odd N
        srl a
        jr nc,.lo
        or 0x80
.lo:    ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld hl,cutbuf
        ld bc,128*256+PATP
        otir
        ret
inx:    cp FACE_X0              ; carry: x inside the face's columns
        ccf
        ret nc
        cp FACE_X1
        ret

; beam: carry: the beam is on the figure's old or new lines
beam:   ld e,(ix+5)
        ld a,(ix+7)
        or a
        jr nz,.w
        ld e,(ix+9)
.w:     ld d,e
        bit 1,(ix+0)
        jr z,.r
        ld a,(ix+9)
        cp d
        jr nc,.n1
        ld d,a
.n1:    cp e
        jr c,.r
        ld e,a
.r:     ld a,(ix+12)
        add a,low heights
        ld l,a
        ld h,high heights
        ld a,e
        add a,(hl)
        ld e,a                  ; E = behind the last line
neg_beam:
        call hlib_line
        ld a,h
        or a
        ld a,l
        jr z,.l
        cp 52                   ; not-address: line 308 on: three lines before the picture's first
        ccf
        ret nc
        xor a
.l:     cp 220                  ; not-address: below the picture
        ret nc
        add a,32+3              ; two lines and a bit before the first one
        cp d
        ccf
        ret nc
        sub 4
        cp e
        ret
off:    ld a,(ix+8)
        ld (ix+4),a
        ld a,(ix+9)
        ld (ix+5),a
        ld a,(ix+10)
        ld (ix+6),a
neg_off:
        ld (ix+7),0
        set 2,(ix+0)
        ret
; wait: IX = a figure that waits: until it is done (or 4,096 looks: no line counter)
wait:   ld bc,4096              ; not-address: looks
.w:     push bc
        call show
        pop bc
        ret nc
        dec bc
        ld a,b
        or c
        jr nz,.w
        jp write
; flush: every figure on the screen that was not drawn since the last time goes off; whatever waits is waited for
flush:  ld ix,figs
        ld b,NFIG
.f:     ld a,(ix+0)
        and 3
        cp 2
        call z,off
        res 0,(ix+0)
        ld de,SIZE
        add ix,de
        djnz .f
finish: ld hl,1024              ; not-address: rounds
        ld (v_polls),hl
.r:     ld ix,figs
        ld bc,NFIG*256
.g:     bit 2,(ix+0)
        jr z,.n
        push bc
        call show
        pop bc
        jr nc,.n
        inc c
.n:     ld de,SIZE
        add ix,de
        djnz .g
        ld a,c
        or a
        ret z
        ld hl,(v_polls)
        dec hl
        ld (v_polls),hl
        ld a,h
        or l
        jr nz,.r
        ret
        INCLUDE "lib/hlib_pace.asm"
        ALIGN 256
layouts: dw l_one,l_two,l_four,l_bat
heights: db 16,16,32,16
l_one:  db 0,0,0, 0xFF
l_two:  db 0,0,0, 12,0,0, 0xFF
l_four: db 0,0,0, 16,0,1, 0,16,2, 16,16,3, 0xFF
l_bat:  db 0,0,0, 16,0,1, 32,0,2, 0xFF
v_pace: ds 26
v_r:    db 0
v_spd:  db 0
v_to:   dw 0
v_hl:   dw 0
v_back: dw 0
v_pat:  db 0
v_num:  db 0
v_fpal: db 0
v_shape: db 2                   ; the shape the bat has at the build's start: the engine writes it
v_polls: dw 0
v_eff:  db 0
v_slot: dw 0
own:    ds 2*NCLIP        ; the figure that holds each cut slot (0: none)
cutbuf: ds 128
balls:  ds 256          ; the two balls' patterns as the start-up code finds them (a painted ball stays painted)
        ALIGN 16
figs:   ds SIZE*NFIG
code_end:
page_end:
        ASSERT page_end <= HOOKS + 0x2000

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours           ; 16 entries a figure type
        ld b,colours_end-colours
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x4B,0          ; 4-bit index 0 see-through
; sprites are seen from column 64 on: left of the field the original's cells are black on black, so a figure that
; leaves by the side gate vanishes behind the wall
        nextreg 0x1C,2          ; not-address: the sprite clip window from its first value
neg_clip: nextreg 0x19,CLIP_X0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld a,P_STAT/2
        out (c),a
        nextreg 0x53,CPAGE+2    ; not-address: MMU slot 3: the other figures' patterns
        ld hl,CWIN
        ld de,NSTAT*128
.u:     ld a,(hl)
        inc hl
        out (PATP),a
        dec de
        ld a,d
        or e
        jr nz,.u
        ld hl,CWIN+KEPT         ; the printer buffer is game data here but for the tail's place: a loader may have used it
        ld de,HW_PRINTER_BUFFER
        ld bc,SITE_START_TAIL-HW_PRINTER_BUFFER
        ldir
        ld hl,CWIN+KEPT+0x80
        ld de,HW_PRINTER_BUFFER+0x80
        ld bc,0x80              ; not-address
        ldir
        nextreg 0x55,PAGE       ; not-address: MMU slot 5: the balls' patterns for the cut at the face
        ld hl,CWIN+128*(P_BALL-P_STAT)
        ld de,balls
        ld bc,128
        ldir
        ld hl,CWIN+128*(P_BALL2-P_STAT)
        ld bc,128
        ldir
        ld hl,empties           ; the figures' pictures, made into patterns by now: emptied for the game
.e:     ld a,(hl)               ; the page ($FF: the end)
        inc hl
        cp 0xFF
        jr z,.ed
        nextreg 0x53,a          ; MMU slot 3
        ld e,(hl)
        inc hl
        ld d,(hl)               ; from here, in slot 3
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)               ; so many pairs: mask $FF, data 0
        inc hl
        ex de,hl
.p:     ld (hl),0xFF
        inc hl
        ld (hl),0
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,.p
        ex de,hl
        jr .e
.ed:    nextreg 0x55,GPAGE      ; not-address
        nextreg 0x53,SPAGE      ; not-address
        nextreg 0x15,0x01       ; sprites on, over the ULA, a higher number in front
        ret
colours: ds 11*16               ; RRRGGGBB: the engine's palette()
colours_end:
empties: ds 16*5+1              ; page, place in slot 3, pairs: the engine's empties()
setup_end:

        SAVEBIN "arkdoh_area.bin",SITE_LOCAL_START_ONCE,area_end-SITE_LOCAL_START_ONCE
        SAVEBIN "arkdoh_page.bin",HOOKS,page_end-HOOKS
        SAVEBIN "arkdoh_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

; Denizen (Players 1988, 128K snapshot, 48K memory in play): the robot, the aliens, the explosions and the muzzle flame as
; hardware sprites over the bare rooms. Engine nexclash/denizen.py, facts games/denizen.md; every game address is a SITE_* name
; (docs/sites/denizen.json). The game draws tiles and then each figure into a back buffer and copies it to the screen once a
; pass. In a lit room the two figure plotters are left out: the figure is noted (picture, column, line), their time and R are
; given back, and the noted list goes to the sprites at the HALT behind the copy (the frame's top border). In a dark or blue
; room (the game's own byte) the original draws. The player's colour paint into the colour buffer is left out in a lit room.
; Code and lists: an own Next page in slot 1, mapped only inside a hook; the entries and four bytes of state in the free area
; at 0x5D00 (the BASIC program's text; the build starts at the machine code's entry and never runs BASIC again).
; R: interrupts off: every hook runs between DI and EI (the plotters run so in the original; the show follows a HALT, so none
; is due; the clears and the colour paint are a few hundred T long). R is set as the original's count would have left it.
        DEVICE ZXSPECTRUMNEXT
CODE_ORG EQU 0x2000                             ; not-address: the hooks' page in slot 1
STUBS   EQU SITE_SCRATCH_AREA
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin, outside the game's memory
PG_PAT  EQU 26                                  ; not-address: 8K pages of the patterns (two)
PG_HOOK EQU 28                                  ; not-address: the 8K page of the hooks
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
MOST    EQU 16                                  ; not-address: figures of a pass at most (the game: 12)
NSPR    EQU 64                                  ; not-address: sprites cleared
; M1 counts: what the original runs from the site to the return point, less the hook's own fetches outside its R pair
R_PLOT  EQU (O_PLOT - 8) & 127
R_PLOT_ORIG EQU (3 - 9) & 127                   ; not-address: DI, LD (nn),SP; the hook's 9
R_FLAME EQU (O_FLAME - 8) & 127
R_CELLS EQU (O_CELLS - 10) & 127
R_ONE   EQU (1 - 9) & 127                       ; not-address: one instruction replaced by CALL (show, wipe, level end, cells dark)
R_TWO   EQU (2 - 10) & 127                      ; not-address: two instructions replaced by CALL and NOP
O_PLOT  EQU 509                                 ; not-address: M1 of the masked plotter
O_FLAME EQU 57                                  ; not-address: M1 of the flame plotter
O_CELLS EQU 107                                  ; not-address: M1 of the colour paint

        INCLUDE "lib/hlib_speed.asm"
HLIB_V_R EQU v_r

        ORG CODE_ORG
        INCLUDE "lib/hlib_r.asm"
hlib_end:

; =============================== the entries, in the free area ===============================
        ORG STUBS
v_r:    ds 3
        ; ---- the masked plotter (the patched DI / LD (nn),SP)
s_plot: di
        HLIB_R_IN
        nextreg 0x51,PG_HOOK
        jp h_plot
x_ret:  nextreg 0x51,0xFF
        HLIB_R_OUT
        ei
        ret
o_plot: nextreg 0x51,0xFF
        HLIB_R_OUT
        ld (SITE_LOCAL_VAR_PLOTTER_SP),sp
        jp SITE_LOCAL_PLOT_BODY
        ; ---- the flame plotter
s_flame:
        di
        HLIB_R_IN
        nextreg 0x51,PG_HOOK
        jp h_flame
o_flame:
        nextreg 0x51,0xFF
        HLIB_R_OUT
        ld (SITE_LOCAL_VAR_FLAME_SP),sp
        jp SITE_LOCAL_FLAME_BODY
        ; ---- behind the copy's HALT (the patched LD A,(flags))
s_show: di
        HLIB_R_IN
        nextreg 0x51,PG_HOOK
        jp h_show
x_show: nextreg 0x51,0xFF
        HLIB_R_OUT
        ld a,(SITE_LOCAL_VAR_FLAGS)
        ei
        ret
        ; ---- the clears
s_clear:
        di
        HLIB_R_IN
        nextreg 0x51,PG_HOOK
        jp h_clear
x_clear:
        nextreg 0x51,0xFF
        HLIB_R_OUT
neg_bc: ld bc,0x0801                            ; not-address: LD B,8 / LD C,1
        ei
        ret
s_wipe: di
        HLIB_R_IN
        nextreg 0x51,PG_HOOK
        jp h_wipe
x_wipe: nextreg 0x51,0xFF
        HLIB_R_OUT
        ld de,0x0707                            ; not-address: the game's own
        ei
        ret
s_end:  di
        HLIB_R_IN
        nextreg 0x51,PG_HOOK
        jp h_end
x_end:  nextreg 0x51,0xFF
        HLIB_R_OUT
        ld de,0x0606                            ; not-address: the game's own
        ei
        ret
        ; ---- the player's colour paint
s_cells:
        di
        HLIB_R_IN
        nextreg 0x51,PG_HOOK
        jp h_cells
x_cells:                                        ; left out: back to the caller's caller
        nextreg 0x51,0xFF
        HLIB_R_OUT
        inc sp
        inc sp
        ei
        ret
o_cells:
        nextreg 0x51,0xFF
        HLIB_R_OUT
        ld a,(SITE_LOCAL_VAR_DIR)
        ei
        ret
stubs_end:
        ASSERT stubs_end <= STUBS + 0x180

; =============================== the hooks' page ===============================
        ORG hlib_end

        MACRO ENTER
        ld (v_sp),sp
        ld sp,HSTACK
        push af
        push bc
        push de
        push hl
        HLIB_SPEED_IN v_speed
        ENDM
        MACRO LEAVE
        HLIB_SPEED_OUT v_speed
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        ENDM

; NZ = a dark or blue room: the original draws
lit:    ld a,(SITE_LOCAL_VAR_ROOM)
        ld e,a
        ld d,0
        ld hl,SITE_LOCAL_TABLE_DARK
        add hl,de
        ld a,(hl)
neg_dark:
        and 3
        ret

; B = picture, C = column, E = line: noted. Carry = no room left
note:   ld a,(v_count)
        cp MOST
        ccf
        ret c
        ld l,a
        add a,a
        add a,l
        ld l,a
        ld h,0
        push de
        ld de,v_list
        add hl,de
        pop de
        ld (hl),b
        inc hl
        ld (hl),c
        inc hl
        ld (hl),e
        ld a,(v_count)
neg_next:
        inc a
        ld (v_count),a
        or a
        ret

h_plot: ENTER
        call lit
        jp nz,plot_orig
        ld hl,(SITE_LOCAL_VAR_PICTURE)
        ld de,-SITE_LOCAL_PICTURES
        add hl,de
        jp nc,plot_orig
        ld de,144                               ; not-address: bytes of a picture
        ld b,0
.d:     or a
        sbc hl,de
        jr c,.dd
        inc b
        ld a,b
        cp 32                                   ; not-address: the 24 x 24 pictures
        jr c,.d
        jp plot_orig
.dd:    add hl,de
        ld a,h
        or l
        jp nz,plot_orig
        ld a,(SITE_LOCAL_VAR_X)
        cp 28                                   ; not-address: outside the buffer (never in play): the original draws
        jp nc,plot_orig
        ld c,a
        ld a,(SITE_LOCAL_VAR_Y)
        cp 105                                  ; not-address: see above
        jp nc,plot_orig
        ld e,a
        push bc
        push de
        ld a,b
        sub 12                                  ; not-address: the aliens' entries 12-23
        cp 12                                   ; not-address: see above
        jr nc,.n
        call alien_set
        pop de
        pop bc
        jp c,plot_orig
        push bc
        push de
        ld b,a
.n:
neg_note:
        call note
        pop de
        pop bc
        jp c,plot_orig
        ; ---- the registers as the plotter leaves them: B = 0, C = column, DE = 0x001C, HL = the figure's place + 24 lines
        ld a,b
        ld b,0
        ld (v_bc),bc
        ld b,a                                  ; B = picture
        ld l,e
        ld h,0
        add hl,hl
        ld d,h
        ld e,l                                  ; DE = 2y
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl                               ; 32y
        or a
        sbc hl,de                               ; 30y
        ld e,c
        ld d,0
        add hl,de
        ld de,SITE_LOCAL_BUFFER + 24 * 30       ; not-address: 24 lines of 30
        add hl,de
neg_hl: ld (v_hl),hl
        ; ---- the plot's time, waited at the game's speed; the player also pays for the colour paint left out
        ld hl,(v_wplot)
        ld a,b
        cp 12                                   ; not-address: pictures 0-11 and 28-31 are the player's
        jr c,.pl
        cp 24                                   ; not-address: 12-23 and 36-59 the aliens'
        jr c,.al
        cp 28                                   ; not-address: see above
        jr c,.w
        cp 36                                   ; not-address: see above
        jr c,.pl
.al:    ld de,(v_walien)
        add hl,de
        jr .w
.pl:    ld de,(v_wplayer)
        add hl,de
.w:     ld (v_wait),hl
        HLIB_SPEED_OUT v_speed
        ld hl,(v_wait)
neg_wait:
        call wait
        ld a,R_PLOT
neg_r:  call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        ld bc,(v_bc)
neg_de: ld de,0x001C                            ; not-address: the plotter's line step
        ld hl,(v_hl)
        jp x_ret
plot_orig:
        ld a,R_PLOT_ORIG
        call hlib_r_set
        LEAVE
        jp o_plot

; A = an alien's picture number 0-11 -> A = the entry of the level whose picture stands in memory, carry = none does
; (the levels load their own over level 1's: the whole picture is compared, never the level byte)
alien_set:
        ld c,a
        ld de,144                               ; not-address: bytes of a picture
        ld hl,0
        or a
        jr z,.z
        ld b,a
.m:     add hl,de
        djnz .m
.z:     ex de,hl                                ; DE = 144 n
        ld hl,(v_sets)
        add hl,de
        call same
        jr nz,.two
        ld a,c
        add a,12                                ; not-address: entries
        or a
        ret
.two:   ld hl,(v_sets)
        add hl,de
        ld de,12 * 144                          ; not-address: level 2's twelve behind level 1's
        add hl,de
        call same
        jr nz,.three
        ld a,c
        add a,36                                ; not-address: entries
        or a
        ret
.three: ld a,c
.r:     sub 3                                   ; not-address: level 3 has three for the four directions
        jr nc,.r
        add a,3                                 ; not-address: see above
        ld de,144                               ; not-address: bytes of a picture
        ld hl,(v_sets)
        inc a
.r2:    dec a
        jr z,.r3
        add hl,de
        jr .r2
.r3:    ld de,24 * 144                          ; not-address: behind levels 1 and 2
        add hl,de
        call same
        jr nz,.none
        ld a,c
        add a,48                                ; not-address: entries
        or a
        ret
.none:  scf
        ret
; HL = a stored picture: Z = the picture to be drawn is it (AF, B lost)
same:   push de
        push hl
        ld de,(SITE_LOCAL_VAR_PICTURE)
        ld b,144                                ; not-address: bytes of a picture
sm_l:   ld a,(de)
neg_set:
        cp (hl)
        jr nz,sm_x
        inc hl
        inc de
        djnz sm_l
sm_x:   pop hl
        pop de
        ret

wait:   dec hl
        ld a,h
        or l
        nop
        nop
        jp nz,wait                              ; 32 T a turn
        ret

h_flame:
        ENTER
        call lit
        jp nz,flame_orig
        ld hl,(SITE_LOCAL_VAR_FLAME_PICTURE)
        ld de,-(SITE_LOCAL_PICTURES + 32 * 144) ; not-address: the four flames behind the 32 big pictures
        add hl,de
        jp nc,flame_orig
        ld a,h
        or a
        jp nz,flame_orig
        ld a,l
        cp 64                                   ; not-address: four of 16 bytes
        jp nc,flame_orig
        and 15
        jp nz,flame_orig
        ld a,l
        rrca
        rrca
        rrca
        rrca
        add a,32                                ; not-address: pictures 32-35
        ld b,a
        ld hl,(SITE_LOCAL_VAR_FLAME_AT)
        ld de,-SITE_LOCAL_BUFFER
        add hl,de
        ld de,30                                ; not-address: a line of the buffer
        ld c,0
.d:     or a
        sbc hl,de
        jr c,.dd
        inc c
        jr .d
.dd:    add hl,de
        ld e,c                                  ; E = line
        ld c,l                                  ; C = column
        call note
        jp c,flame_orig
        ld hl,(SITE_LOCAL_VAR_FLAME_AT)
        ld de,7 * 30                            ; not-address: seven lines on
        add hl,de
        ld (v_hl),hl
        ld hl,(SITE_LOCAL_VAR_FLAME_PICTURE)
        ld de,14                                ; not-address: the last pair of 8 lines
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld (v_de),de
        HLIB_SPEED_OUT v_speed
        ld hl,(v_wflame)
        call wait
        ld a,R_FLAME
        call hlib_r_set
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        ld bc,0x001E                            ; not-address: the flame plotter's line step
        ld de,(v_de)
        ld hl,(v_hl)
        jp x_ret
flame_orig:
        ld a,R_PLOT_ORIG
        call hlib_r_set
        LEAVE
        jp o_flame

; ---- the player's colours: left out in a lit room (the sprite carries them) ------------------------------------------------
h_cells:
        ENTER
        call lit
neg_cells:
        jr nz,.orig
        ld a,(SITE_LOCAL_VAR_DIR)
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de                               ; 9 x direction
        ld de,SITE_LOCAL_TABLE_COLOURS + 8      ; not-address: the ninth cell's byte
        add hl,de
        ld (v_de),hl
        ld b,(hl)
        ld c,0x1C                               ; not-address: as the paint leaves it
        ld (v_bc),bc
        ld a,(SITE_LOCAL_VAR_CELL_Y)
        rrca
        rrca
        rrca
        and 31
        ld l,a
        ld h,0
        add hl,hl
        ld d,h
        ld e,l
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        or a
        sbc hl,de                               ; 30 x row
        ld a,(SITE_LOCAL_VAR_CELL_X)
        ld e,a
        ld d,0
        add hl,de
        ld de,SITE_LOCAL_COLOURS + 2 * 30 + 2   ; not-address: the third row's third cell
        add hl,de
        ld (v_hl),hl
        ld a,R_CELLS
        call hlib_r_set
        HLIB_SPEED_OUT v_speed
        pop hl
        pop de
        pop bc
        pop af
        ld sp,(v_sp)
        ld bc,(v_bc)
        ld de,(v_de)
        ld hl,(v_hl)
        jp x_cells
.orig:  ld a,R_ONE
        call hlib_r_set
        LEAVE
        jp o_cells

; ---- the noted figures to the sprites, in the order the game drew them (the later in front) ----------------------------------
h_show: ENTER
        push ix
        ld c,0                                  ; C = sprites used
        ld a,(v_count)
        or a
        jr z,sh_off
        ld b,a
        ld ix,v_list
sh_fig: push bc
        ld a,(ix+0)
        ld l,a
        ld h,0
        add hl,hl
        ld de,t_ptr
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)                               ; DE = the picture's list
        ld a,(de)
        ld (v_pal),a
        inc de
        ld a,(de)
        ld b,a                                  ; B = its sprites
        inc de
        ld a,(ix+1)
        add a,a
        add a,a
        add a,a                                 ; dot of the column, 0..216
        ld l,a
        ld h,0
        ld a,l
        add a,32 + 8                            ; not-address: the sprites' margin and the play area's edge
        ld l,a
        jr nc,sh_x
        inc h
sh_x:   ld (v_x),hl
        ld a,(ix+2)
        add a,32 + 8                            ; not-address: see above
        ld (v_y),a
sh_spr: ld a,c
        nextreg 0x34,a
        ld a,(de)                               ; dx, signed
        inc de
        ld l,a
        add a,a
        sbc a,a
        ld h,a
        push de
        ld de,(v_x)
        add hl,de
        pop de
        ld a,l
        nextreg 0x35,a
        ld a,(de)                               ; dy
        inc de
        push hl
        ld hl,v_y
neg_y:  add a,(hl)
        pop hl
        nextreg 0x36,a
        ld a,(v_pal)
        or h
        nextreg 0x37,a
        ld a,(de)                               ; attribute 3
        inc de
        ld l,a
        ld a,(de)                               ; attribute 4
        inc de
        nextreg 0x39,a
        ld a,l
        nextreg 0x38,a
        inc c
        djnz sh_spr
        ld de,3                                 ; not-address: bytes of a note
        add ix,de
        pop de
        ld b,d                                  ; the figures left; C goes on counting the sprites
        djnz sh_fig
        ; ---- what was on show and is not used now goes off
sh_off: ld a,(v_shown)
        ld b,a
        ld a,c
        ld (v_shown),a
        ld a,b
        sub c
        jr c,sh_done
        jr z,sh_done
        ld b,a
neg_off:
sh_h:   ld a,c
        nextreg 0x34,a
        nextreg 0x38,0
        inc c
        djnz sh_h
sh_done:
        xor a
neg_empty:
        ld (v_count),a
        pop ix
        ld a,R_ONE
        call hlib_r_set
        LEAVE
        jp x_show

; ---- every sprite off, the list empty -----------------------------------------------------------------------------------
hide:   xor a
        ld (v_count),a
        ld (v_shown),a
        ld b,NSPR
neg_hide:
hi_l:   nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz hi_l
        ret
h_clear:
        ENTER
neg_clear:
        call hide
        ld a,R_TWO
        call hlib_r_set
        LEAVE
        jp x_clear
h_wipe: ENTER
neg_wipe:
        call hide
        ld a,R_ONE
        call hlib_r_set
        LEAVE
        jp x_wipe
h_end:  ENTER
neg_end:
        call hide
        ld a,R_ONE
        call hlib_r_set
        LEAVE
        jp x_end

v_sp:   dw 0
v_speed: db 0
v_count: db 0
v_shown: db 0
v_list: ds 3 * MOST
v_bc:   dw 0
v_de:   dw 0
v_hl:   dw 0
v_wait: dw 0
v_x:    dw 0
v_y:    db 0
v_pal:  db 0
v_wplot: dw 1                                   ; waits in turns of 32 T: stored by the build
v_wplayer: dw 0
v_wflame: dw 1
v_walien: dw 0
v_sets: dw 0                                    ; the alien pictures of the three levels: stored by the build
        ds 64                                   ; not-address: the hooks' stack
HSTACK:
t_ptr:  ds 60 * 2                               ; a list an entry: stored by the build, the lists and alien pictures behind
t_data:
code_end:
        ASSERT code_end < 0x2A00                ; not-address: room for the lists and pictures in the 8K page

; =============================== the start-up, called once by the loader stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,colours
        ld c,0
.f:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        dec c
        jr nz,.f
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
        ld a,PG_PAT
.pg:    nextreg 0x51,a
        push af
        ld hl,SLOT1
        ld d,64                                 ; not-address: patterns a page
.t:     ld bc,0x8000 + 0x5B                     ; not-address: 128 bytes to the pattern port
.o:     outinb
        djnz .o
        dec d
        jr nz,.t
        pop af
        inc a
        cp PG_PAT + 2
        jr nz,.pg
        nextreg 0x51,0xFF
        nextreg 0x1C,2
        nextreg 0x19,8                          ; sprites in the play area alone
        nextreg 0x19,247
        nextreg 0x19,8
        nextreg 0x19,135
        nextreg 0x15,0x01                       ; sprites on, the later one in front
        ret
colours: ds 256                                 ; stored by the build
setup_end:

        SAVEBIN "denizen_code.bin",CODE_ORG,code_end-CODE_ORG
        SAVEBIN "denizen_setup.bin",SETUP_ORG,setup_end-SETUP_ORG
        SAVEBIN "denizen_area.bin",STUBS,stubs_end-STUBS

; Gyroscope (Melbourne House 1985, 128K) - the gyroscope, the tops, the balls and the sparks as hardware sprites
; (games/gyroscope.md). Every game address is a SITE_* name (docs/sites/gyroscope.json); hardware values are HW_* names.
; The game saves the scenery under each figure, plots the figure and puts the scenery back a pass later. The graphics of
; frames 0-22 are empty in the build, so all of that runs in its own time and leaves plain scenery. The patch:
; - e_player, e_other (the plotter's CALLs): the figure's frame and place kept;
; - e_show (the HALT of a pass): the HALT, then the three sprites, then the rest of the game's own wait loop;
; - e_fall (the falling player), e_burst (the crash burst, which stays on the ULA and takes the player's place);
; - e_clear, e_level, hide_sprites: the sprites the original erases there go off;
; - e_scroll: the others go up with the scrolled picture; e_title: figures go as the title picture is written over them;
; - e_text: a box printed over figures: what its cells cover is cut out of the sprites, row by row.
; A sprite's attributes change only while the beam is off its old and its new lines. Entries in the loader's old BASIC lines
; (the trampolines), everything else in a page of its own at 0xA000-0xBFFF, mapped inside the hooks only: the interrupt's code,
; the stack and what the hooks read are elsewhere. Interrupts stay as they are; only e_show (behind the interrupt) and the few lines
; of a cut run at 28 MHz, so the game's sound routine, which runs in the interrupt, keeps its pitch.

        DEVICE ZXSPECTRUMNEXT

PAGE    EQU 21          ; not-address: the hook page: the upper half of the loader stub's bank
GPAGE   EQU 5           ; not-address: the game's page in that slot
SETUP_ORG EQU 0xD000    ; not-address: the loader stub's setup origin
SETUP_PAGE EQU 0xE000   ; not-address: where the setup sees the hook page
HOOKS   EQU 0xA000      ; not-address: where the hooks run
NPAT    EQU 23          ; not-address: 4-bit patterns, frames 0-22
CUT     EQU 24          ; not-address: patterns 24-29: the cut figures, two for each
ATTRP   EQU 0x57        ; not-address: the sprite attribute port
PATP    EQU 0x5B        ; not-address: the sprite pattern port
LINES   EQU 311         ; not-address: lines a frame, 128K timing
LOOPS   EQU 10          ; not-address: the game's wait loop
LOOPL   EQU 22          ; not-address: lines one round of it takes
PADN    EQU 18          ; not-address: rounds of the hook's own pad in place of one round of the loop

        INCLUDE "lib/hlib_speed.asm"
HLIB_V_PACE EQU v_pace
HLIB_PACE_NL EQU LINES
        DEFINE HLIB_PACE_LEAN

        MACRO ENTRY hook
        nextreg 0x55,PAGE       ; not-address: MMU slot 5
        jp hook
        ENDM

; every register kept; R as behind the original's instructions: k = what the hook's own fetches come to
        MACRO KEEP
        push af
        ld a,r
        ld (v_r),a
        push bc
        push de
        push hl
        push ix
        ENDM
        MACRO BACK k
        pop ix
        pop hl
        pop de
        pop bc
        ld a,(v_r)
        add a,k
        and 0x7F
        ld r,a
        pop af
        ENDM
        MACRO TO target         ; leave to a routine of the game
        push hl
        ld hl,target
        ex (sp),hl
        jp x_ret
        ENDM

; ---- the entries (game memory) ----
        ORG SITE_LOCAL_HOOK_AREA
e_show: halt
        ENTRY h_show
e_player: ENTRY h_player
e_other: ENTRY h_other
e_fall: ENTRY h_fall
e_burst: ENTRY h_burst
e_scroll: ENTRY h_scroll
e_level: ENTRY h_level
e_clear: ENTRY h_clear
hide_sprites: ENTRY h_wipe
e_title: ENTRY h_title
e_text: ENTRY h_text
x_ret:  nextreg 0x55,GPAGE
        ret
area_end:
        ASSERT area_end <= SITE_START_TAIL

; ---- the hook page ----
        ORG HOOKS
; a figure: wanted: +0 pattern, +1 y, +3 x, +4 shown; on the screen: +5 y, +6 shown, +7 pattern, +8 x; +9 its sprite,
; +10 which of its two cut patterns is next, +11 its buffer
FIG     EQU 18                  ; not-address: twice the game's record of 9 bytes, so a record's offset gives its figure
s0:     db 0,0,0,0,0, 0,0,0,0, 0,0
        dw buf
        ds 5
s1:     db 0,0,0,0,0, 0,0,0,0, 1,0
        dw buf+128
        ds 5
s2:     db 0,0,0,0,0, 0,0,0,0, 2,0
        dw buf+256
        ds 5
; a pattern's palette (high nibble) and how many rows higher its picture stands in it: the engine fills in 0-22
tab:    ds 32
        ASSERT high tab == high (tab+31)
        ASSERT high s0 == high (s2+FIG)

        ALIGN 16
plot_t: ds 16                   ; the plot's time by shift, less the hook's, in rounds of 26 T: the engine fills them in
        ASSERT high plot_t == high (plot_t+15)

; ---- CALL plotter -> the player ----
h_player:
        ld (s0),a
        ld (s0+1),bc            ; y, and B into the unused byte
        ld (s0+2),de            ; E there, x
        ld hl,s0+4
        ld (hl),1
        ld a,r
        sub 19                  ; not-address: the hook's own fetches
        and 0x7F
        ld r,a
        ld a,(s0)
        ld hl,SITE_PLOTTER_ENTRY
        push hl
        jp x_ret
; ---- CALL plotter -> one of the others, IX = its record ----
h_other:
        ld (v_a),a
        ld a,ixl
        sub low SITE_FIGURE_TABLE
        add a,a                 ; 0 or 18
        add a,low s1
        ld l,a
        ld h,high s1
        ld a,(v_a)
        ld (hl),a
        inc l
        ld (hl),c
        inc l
        inc l
        ld (hl),d
        inc l
neg_other:
        ld (hl),1
        ld a,r
        sub 29                  ; not-address: the hook's own fetches
        and 0x7F
        ld r,a
        ld a,(v_a)
        ld hl,SITE_PLOTTER_ENTRY
        push hl
        jp x_ret
; ---- CALL plotter -> the falling player: his plot is left out (an empty picture) and its time spent here: the sprite goes up at
; the plot's end, and what the hook and its wait for the beam take comes off that time, so the fall keeps the original's length ----
h_fall: ld (s0),a
        ld (s0+1),bc
        ld (s0+2),de
        KEEP
        ld hl,s0+4
neg_fall:
        ld (hl),1
        ld a,d                  ; the plot's time goes by the picture's shift
        and 7
        add a,a
        add a,low plot_t
        ld l,a
        ld h,high plot_t
        ld e,(hl)
        inc l
        ld d,(hl)
        ex de,hl
        call delay
        ld ix,s0
        ld hl,1024              ; not-address: as beam counts
        ld (v_polls),hl
        call commit
        ld hl,1024              ; not-address
        ld de,(v_polls)
        or a
        sbc hl,de               ; the looks at the beam's line, 13 rounds each
        ld a,l
        cp LOOKS
        jr c,.l
        ld a,LOOKS
.l:     ld l,a
        ld a,LOOKS
        sub l
        ld l,a
        ld h,0
        ld d,h
        ld e,l
        add hl,hl
        add hl,de
        add hl,hl
        add hl,hl
        add hl,de               ; x 13
        call delay
        BACK 0
        jp x_ret
LOOKS   EQU 14                  ; not-address: the most looks a figure's lines take
delay:  inc hl                  ; HL rounds of 26 T
.d:     dec hl
        ld a,h
        or l
        jr nz,.d
        ret
; ---- CALL plotter -> the burst ----
h_burst:
        call SITE_PLOTTER_ENTRY
        push af
        ld a,(s0+4)             ; 30 bursts: the sprite goes at the first
        or a
        jr z,.n
        pop af
        KEEP
        call off0
        BACK 116
        jp x_ret
.n:     pop af
        jp x_ret
off0:   ld ix,s0
neg_burst:
        ld (ix+4),0
        jp commit
; ---- CALL the scroll of one row -> the others go with the picture: half the row before the ROM's scroll (two frames, line by
; line), half behind it ----
h_scroll:
        KEEP
        call ups
        BACK 0
        call SITE_LOCAL_ROM_SCROLL
        KEEP
        call ups
        BACK 112
        jp x_ret
ups:    ld ix,s0
        call up
        ld ix,s1
        call up
        ld ix,s2
up:     ld a,(ix+4)
        or a
        ret z
        ld a,(ix+1)
neg_scroll:
        sub 4
        ld (ix+1),a
        jr z,.o
        jp nc,commit
.o:     ld (ix+4),0             ; all of it above the view
        jp commit
; ---- CALL the scroll to the next screen: the player is off ----
h_level:
        KEEP
        call off0
        BACK 114
        TO SITE_LOCAL_SCROLL_ENTRY
; ---- CALL Z,the others' erase ----
h_clear:
        KEEP
        call off1
        BACK 114
        TO SITE_LOCAL_OTHERS_ERASE
off1:   ld ix,s1
neg_clear:
        ld (ix+4),0
        call commit
        ld ix,s2
        ld (ix+4),0
        jp commit
; ---- CALL the ROM's clear of the view ----
h_wipe:
        KEEP
        call off0
        call off1
        BACK 114
        TO SITE_LOCAL_ROM_CLEAR

; ---- the three figures as wanted ----
all:    ld ix,s0
        call commit
        ld ix,s1
        call commit
        ld ix,s2
; commit: IX = a figure: its sprite as wanted, written while the beam is off its old and new lines. Keeps IX only
commit: ld a,(ix+4)
        or (ix+6)
        ret z
        ld a,(ix+0)
        add a,low tab
        ld l,a
        ld h,high tab
        ld c,(hl)
        ld a,c
        and 15
        add a,(ix+1)
        ld b,a                  ; B = the sprite's first line, C = the pattern's palette
        ld a,(ix+4)
        cp (ix+6)
        jr nz,.go
        ld a,(ix+0)
        cp (ix+7)
        jr nz,.go
        ld a,(ix+3)
        cp (ix+8)
        jr nz,.go
        ld a,b
        cp (ix+5)
        ret z
.go:    ld d,b
        ld a,(ix+6)
        or a
        jr z,.new
        ld d,(ix+5)
.new:   ld e,d
        ld a,(ix+4)
        or a
        jr z,.r
        ld a,b
        cp d
        jr nc,.n1
        ld d,a
.n1:    cp e
        jr c,.r
        ld e,a
.r:     push bc
        ld a,d
        sub 5                   ; the beam needs these lines to get there while the attributes go out at 3.5 MHz
        ld d,a
        ld a,e
        add a,16
        ld e,a
        call beam
        pop de                  ; D = line, E = palette
        ld a,(ix+9)
        ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,ATTRP
        ld h,0
        ld a,(ix+3)
        ld (ix+8),a
        add a,32
        out (c),a
        rl h
        ld a,d
        ld (ix+5),a
        add a,32
        out (c),a
        ld a,e
        and 0xF0
        or h
        out (c),a
        ld a,(ix+0)
        ld (ix+7),a
        ld l,a
        srl a
        or 0x40                 ; a fifth byte follows
        ld h,a
        ld a,(ix+4)
        ld (ix+6),a
        or a
        jr z,cm_h
neg_show:
        set 7,h
cm_h:   out (c),h
        ld a,l
        rrca
        rrca
        and 0x40
        or 0x80                 ; 4-bit, N6
        out (c),a
        ret
; beam: until the video line is outside D-E (or 1,024 looks: no line counter). AF, BC, HL lost
beam:   ld hl,1024              ; not-address: looks
        ld (v_polls),hl
neg_beam:
.w:     call hlib_line
        ld a,h
        or a
        ret nz
        ld a,l
        cp d
        ret c
        cp e
        jr z,.c
        ret nc
.c:     ld hl,(v_polls)
        dec hl
        ld (v_polls),hl
        ld a,h
        or l
        jr nz,.w
        ret

; ---- HALT / LD B,10 -> the sprites of the pass before; B = the rounds of the wait loop left ----
h_show: KEEP
        HLIB_SPEED_IN_ABC v_spd
        call hlib_line
        ld (v_line),hl
        call all
        call hlib_line
        ld de,(v_line)
        or a
        sbc hl,de               ; the lines the hook waited for the beam: taken off the game's own wait
        jr nc,.p
        ld de,LINES
        add hl,de
.p:     ld b,LOOPS-1
        ld de,LOOPL
.d:     or a
        sbc hl,de
        jr c,.r
        dec b
        ld a,b
        dec a
        jr nz,.d
        ld l,LOOPL-PADN+1
        jr .x
.r:     add hl,de
.x:     ld a,b
        ld (v_a),a
        ld a,LOOPS
        sub b
        add a,a                 ; a round of the loop is 770 fetches: 2 of 128
        ld (v_n),a
        ld a,PADN
        sub l
        ld l,a
        HLIB_SPEED_OUT_A v_spd
        ld a,l
        dec a
        jp m,.q
        inc a
.l:     ld b,16                 ; not-address: 226 T
        djnz $
        dec a
        jr nz,.l
.q:     pop ix
        pop hl
        pop de
        pop bc
        ld a,(v_r)
        ld b,a
        ld a,(v_n)
        add a,b
        add a,115
        and 0x7F
        ld r,a
        ld a,(v_a)
        ld b,a
        pop af
        jp x_ret

; ---- LD BC,6912 of the title's unpacker -> its two loops for the picture's thirds; back in the game for the colours ----
h_title:
        pop af                  ; the return address: left through one of the unpacker's own places
        ld (v_ix),ix
        push hl
        push de
        call all
        pop de
        pop hl
        ld a,0xFF
        ld (v_n),a
        call third
.l:     ld a,(hl)
        ldi
        jp po,.f1
.z:     or a
        jr nz,.l
        ld a,(hl)
        inc hl
        or a
        jr z,.l
.r:     push af
        ld a,0
        ld (de),a
        inc de
        dec bc
        ld a,b
        or c
        jr z,.f2
.y:     pop af
        dec a
        jr nz,.r
        jr .l
.f1:    push af
        call third
        jr z,.e1
        pop af
        jr .z
.f2:    call third
        jr nz,.y
        ld ix,(v_ix)
        TO SITE_LOCAL_TITLE_RUN
.e1:    pop af
        ld ix,(v_ix)
        TO SITE_LOCAL_TITLE_LITERAL
; third: the next third of the screen (NZ, BC = its bytes; its figures off), or Z, BC = the colours'
third:  ld a,(v_n)
        inc a
        ld (v_n),a
        cp 3
        ld bc,0x300             ; not-address: the attribute bytes
        ret z
        push hl
        push de
        ld ix,s0
        call .o
        ld ix,s1
        call .o
        ld ix,s2
        call .o
        pop de
        pop hl
        ld bc,0x800             ; not-address: a third's bytes
        or 1
        ret
.o:     ld a,(ix+1)
        rlca
        rlca
        and 3
        ld c,a
        ld a,(ix+1)
        add a,15
        rlca
        rlca
        and 3
        ld b,a
        ld a,(v_n)
        cp c
        jr z,.k
        cp b
        ret nz
.k:
neg_title:
        ld (ix+4),0
        jp commit

; ---- CALL the inline text printer: its loop, and at every AT the row's cells cut out of the figures ----
h_text:
        ld (v_a),a
        push hl
        push de
        push bc
        push ix
        call all
        pop ix
        pop bc
        pop de
        pop hl
        ld a,(v_a)
        pop hl                  ; the printer's own steps from here
        push hl
        push hl
.l:     ld a,(hl)
        cp 0x16                 ; AT
        call z,cut
        ld a,(hl)
        rst 0x10
        pop hl
        inc hl
        ld a,(hl)
        cp 0x80
        jr z,.e
        push hl
        jr .l
.e:     cp 0x80
        inc hl
        pop bc
        push hl
        jp x_ret
; cut: HL = AT, row, column, the row's characters. HL kept
cut:    push hl
        push de
        push bc
        push ix
        inc hl
        ld a,(hl)
        add a,a
        add a,a
        add a,a
        ld (v_top),a            ; the row's first line
        inc hl
        ld a,(hl)
        add a,a
        add a,a
        add a,a
        ld (v_left),a           ; its first pixel
        ld b,0
.n:     inc hl
        ld a,(hl)
        cp 0x20
        jr c,.m
        cp 0x80
        jr nc,.m
        inc b
        jr .n
.m:     ld a,b
        or a
        jr z,.x
        add a,a
        add a,a
        add a,a
        ld (v_wide),a
        ld ix,s0
        call .f
        ld ix,s1
        call .f
        ld ix,s2
        call .f
.x:     pop ix
        pop bc
        pop de
        pop hl
        ret
.f:     ld a,(ix+6)             ; on the screen: its line in +5, its x in +8
        or a
        ret z
        ld a,(v_top)
        sub (ix+5)              ; the row's first line in the pattern: -7 to 15
        ld l,8
        jr nc,.a
        add a,l
        ret nc                  ; all above the figure
        ret z
        ld l,a
        xor a
        jr .b
.a:     cp 16
        ret nc                  ; below it
        ld c,a
        add a,l
        sub 16
        jr c,.a1
        neg
        add a,l
        ld l,a
.a1:    ld a,c
.b:     ld (v_row),a
        ld a,l
        ld (v_rows),a
; the columns: first = left - x, 0-15; end = first + wide
        ld a,(v_left)
        ld e,a
        ld d,0
        ld l,(ix+8)
        ld h,d
        ex de,hl
        or a
        sbc hl,de               ; HL = the box's left side in the figure
        ld a,(v_wide)
        ld e,a
        ld d,0
        push hl
        add hl,de               ; its right side
        ld a,h
        or a
        jr z,.p
        pop hl
        bit 7,a
        ret nz                  ; left of the figure
        push hl
        ld l,16
.p:     ld a,l
        cp 17
        jr c,.p1
        ld a,16
.p1:    ld e,a                  ; E = the end, 0-16
        pop hl
        bit 7,h
        jr z,.g
        ld l,0
        jr .g1
.g:     ld a,h
        or a
        ret nz
.g1:    ld a,l
        cp e
        ret nc                  ; right of it, or nothing
        ld d,a                  ; D = the first column
        push de
        HLIB_SPEED_IN_ABC v_spd ; short: a few lines, no wait for the beam inside
        ld a,(ix+0)
        cp CUT
        jr nc,.have
        ld b,a                  ; the figure's own picture into its buffer
        ld c,0
        srl b
        rr c
        ld hl,pats
        add hl,bc
        ld e,(ix+11)
        ld d,(ix+12)
        ld bc,128
        ldir
        ld a,(ix+0)
        call where
        ld c,(hl)
        ld a,(ix+9)             ; its two cut patterns get its palette
        add a,a
        add a,CUT
        call where
        ld (hl),c
        inc l
        ld (hl),c
.have:  pop de
        ld a,(v_rows)
        ld b,a
        ld a,(v_row)
ct_y:   push af
        push bc
        add a,a
        add a,a
        add a,a
        ld l,(ix+11)
        ld h,(ix+12)
        add a,l
        ld l,a
        adc a,h
        sub l
        ld h,a                  ; the row's 8 bytes
        ld c,d
ct_c:   push hl
        ld a,c
        srl a
        ld b,a
        add a,l
        ld l,a
        ld a,0
        adc a,h
        ld h,a
        ld a,0xF0
        bit 0,c
        jr nz,ct_odd
        ld a,0x0F
ct_odd:
neg_cut:
        and (hl)
        ld (hl),a
        pop hl
        inc c
        ld a,c
        cp e
        jr nz,ct_c
        pop bc
        pop af
        inc a
        djnz ct_y
; up with it, into the pattern of the two that is not on the screen
        ld a,(ix+10)
        xor 1
        ld (ix+10),a
        ld c,a
        ld a,(ix+9)
        add a,a
        add a,c
        add a,CUT
        ld (ix+0),a
        srl a
        jr nc,ct_ev
        or 0x80                 ; the slot's second half
ct_ev:  ld bc,HW_PORT_SPRITE_SLOT
        out (c),a
        ld c,PATP
        ld b,128
        ld l,(ix+11)
        ld h,(ix+12)
        otir
        HLIB_SPEED_OUT_A v_spd
        jp commit
where:  add a,low tab
        ld l,a
        ld h,high tab
        ret

        INCLUDE "lib/hlib_pace.asm"
v_pace: ds 26
v_a:    db 0
v_n:    db 0
v_r:    db 0
v_spd:  db 0
v_line: dw 0
v_polls: dw 0
v_ix:   dw 0
v_top:  db 0
v_left: db 0
v_wide: db 0
v_row:  db 0
v_rows: db 0
code_end:
        ALIGN 256
pats:   ds NPAT*128             ; the engine fills them in
buf:    ds 3*128
page_end:
        ASSERT page_end <= HOOKS + 0x2000

; ---- start-up, called once by the stub ----
        ORG SETUP_ORG
setup:  nextreg 0x43,0x20       ; sprite palette 0, auto-increment
        nextreg 0x40,0
        ld hl,colours           ; 16 entries a figure type: 1 its lines, 2 its body, 3 the outline, 4-15 for paint
        ld b,colours_end-colours
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x4B,0          ; 4-bit index 0 see-through
        ld bc,HW_PORT_SPRITE_SLOT
        xor a
        out (c),a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp 128
        jr nz,.h
        xor a
        out (c),a
        ld hl,pats-HOOKS+SETUP_PAGE
        ld de,NPAT*128
.u:     ld a,(hl)
        inc hl
        out (PATP),a
        dec de
        ld a,d
        or e
        jr nz,.u
        nextreg 0x1C,2          ; the sprite clip window from its first value: the game's view, rows 2-23
neg_clip:
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,16
        nextreg 0x19,191
        nextreg 0x15,0x01       ; sprites on, over the ULA, a higher number in front
        ret
colours: ds 4*16                ; RRRGGGBB: the engine's palette()
colours_end:
setup_end:

        SAVEBIN "gyroscope_area.bin",SITE_LOCAL_HOOK_AREA,area_end-SITE_LOCAL_HOOK_AREA
        SAVEBIN "gyroscope_page.bin",HOOKS,page_end-HOOKS
        SAVEBIN "gyroscope_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

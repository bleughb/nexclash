; Rod-Land with "Painted scenery": the hooks of asm/rod_land_hooks.asm for the painted pictures (asm/rod_land_paint.asm), which
; asm/rod_land_pack.asm puts into the alternate ROM once the pack has passed, and the page PAINTPG with the larger parts, at slot 0 while they
; run (interrupts off).
        DEFINE PAINTED
        INCLUDE "rod_land_shared.asm"
        INCLUDE "lib/hlib_iff.asm"
        INCLUDE "rod_land_hooks.asm"

        ASSERT ROM_ORG == 0x2000 + ROMAT        ; not-address: where ALTPAGE stands
        ASSERT rom_end - ROM_ORG <= ROMLEN
        ASSERT hlib_pace_tick == A_TICK
        ASSERT TAB == TABPG && PATPAGE == PATPG

        ORG 0x0000                              ; not-address: PAINTPG at slot 0
p_vars: DS 0x10                                 ; V_*
        jp p_music
        ASSERT $ - 3 == A_MUSIC
B_NEW   EQU $                                   ; the box to be drawn: picture (255 none), first column, columns, first line, line after the last, lines left out at the top
        DS 6
B_HID:  DB 0                                    ; the hidden picture's first page
B_OLD:  DW 0                                    ; what stands there: a B_NEW
B_V0:   DB 0
B_V1:   DB 0
B_STATE: DS 2 * 6 * 6                           ; what each of the two pictures holds: six boxes
B_REC:  DS 6 * 3                                ; the game's records of this pass: picture, line + 32, column / 2
B_LIM:  DB 0                                    ; lines the game shows of it
N_SEEN: DS 26                                   ; the panel's digits and letters as they are on Layer 2; 255 not known
N_NEW:  DS 26
P_TM:   DW 0                                    ; lines waited

; ---- a scene's picture from the pack -------------------------------------------------------------------------------------------------
p_load: ld a,(V_STATE)
        or a
        call z,p_bare
        cp 4
        jr c,.dark
        nextreg 0x62,0                          ; from a page that was not dissolved
        call p_inks.usual
        call p_bare
.dark:
        ld a,0x57                               ; not-address: NextReg number
        call p_nr
        push af
        nextreg 0x57,PACKPG
        ld a,(V_PCOL)
        or a
        call nz,p_scenecol
        ld a,(SITE_LOCAL_DATA_SCENE_NUMBER)
        ld e,a
        ld d,J_SCENE
        ld (V_HAVE),a
        call 0xFFFD                             ; not-address: the reader's way in
        pop af
        nextreg 0x57,a
        call hlib_pace_tick
        ld hl,(HLIB_V_PACE + 2)
        ld (V_WAITED),hl
        xor a
        ld (HLIB_V_PACE + 10),a                 ; the window is closed
        ld a,(SITE_LOCAL_DATA_SCENE_NUMBER)
        ld hl,p_bosses
        ld bc,4
        cpir
        ld a,0
        jr nz,.n
        inc a
.n:     ld (V_BOSS),a
        ld a,2
        ld (V_STATE),a
        ret
p_bosses: DB 3, 12, 29, 34
; A = a NextReg -> A = what it holds. BC lost
p_nr:   ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
        inc b
        in a,(c)
        ret

; nothing but black till the next picture; p_bar: the panel stays
p_bare: ld a,255                                ; Layer 2's window: from a column behind its last
        jr p_bar.a
p_bar:  xor a
.a:     nextreg 0x1C,1
        nextreg 0x18,a
        cpl
        nextreg 0x18,a
        nextreg 0x18,176
        nextreg 0x18,191
        nextreg 0x1C,4
        nextreg 0x1A,255                        ; the game's screen: none of it
        nextreg 0x1A,0
        nextreg 0x1A,191
        nextreg 0x1A,0
        nextreg 0x15,0x01                       ; sprites over Layer 2 over the screen
        ld bc,HW_PORT_LAYER2
        ld a,2
        out (c),a
        ld a,1
        ld (V_STATE),a
        ret

; ---- the scene's first change of screens ----------------------------------------------------------------------------------------------
; Slot 2: WORK, slot 3: TAB, as at every change of screens
p_first:
        ex af,af'
        push af
        ex af,af'
        call .do
        ex af,af'
        pop af
        ex af,af'
        ret
.do:    ld a,(V_FSPD)
        ld (V_SPD),a
        call hlib_pace_open
        call p_bake
        call hlib_pace_tick
        ld a,(V_BOSS)
        or a
        call nz,p_twice
        call p_colours
        ld a,255
        ld hl,N_SEEN
        ld b,26
.n:     ld (hl),a
        inc hl
        djnz .n
        call p_panel
; the original's time from the scene's load to here, less what the game's part of it takes at 28 MHz
        ld a,(SITE_LOCAL_DATA_SCENE_NUMBER)
        ld hl,p_times
        add hl,a
        add hl,a
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,(V_WAITED)
        ex de,hl
        or a
        sbc hl,de                               ; what is left to wait
        jr c,.go
        ld (P_TM),hl
.w:     call hlib_pace_tick
        ld hl,(HLIB_V_PACE + 2)
        ld de,(P_TM)
        or a
        sbc hl,de
        jr c,.w
.top:   call hlib_line                          ; to the bottom border: the pictures change out of the beam's way
        ld de,192
        or a
        sbc hl,de
        jr c,.top
.go:    ld hl,0
        ld (HLIB_V_PACE + 4),hl                 ; no debt
        xor a
        ld (HLIB_V_PACE + 10),a
        ld (V_BUF),a
        ld (V_DREW),a
        nextreg 0x12,LA / 2
        nextreg 0x1C,1
        nextreg 0x18,0
        nextreg 0x18,255
        nextreg 0x18,0
        nextreg 0x18,191
        ld a,3
        ld (V_STATE),a
        ret

; platforms, ladders and doors of the game's cell map onto LA. A flower is a sprite
p_bake: nextreg 0x56,KITPG                      ; slot 6 has the game's page of the port 0x7FFD: put back below
        ld hl,SITE_LOCAL_DATA_CELLS
        ld c,0                                  ; row * 16
.r:     ld b,16
.c:     push bc
        push hl
        ld a,(hl)
        sub 4
        jr c,.no                                ; 2: nothing
        cp 16
        jr nc,.no
        rrca
        ld e,a                                  ; 0 platform, 1 ladder top, 2 ladder, 3 flower, 4 to 7 the door
        cp 3
        jr z,.no
        jr nc,.door
        dec a
        jr z,.kit                               ; 1 -> 0
        ld a,1
        dec e
        dec e
        jr z,.kit
        ld a,(SITE_LOCAL_DATA_SCENE_NUMBER)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,T_SCN + 7
        ld a,(hl)
        add a,high K_PLAT
        jr .kit
.door:  sub 4
        add a,high K_DOOR
.kit:   add a,0xC0                              ; not-address: where slot 6 stands
        ld h,a
        ld l,0
        ld a,16
        sub b
        swapnib
        ld e,a                                  ; its first column
        ld a,c                                  ; row * 16 = its first line
        and 0xE0
        rlca
        rlca
        rlca
        add a,LA
        nextreg 0x52,a
        ld a,c
        and 0x1F
        or 0x40                                 ; not-address: where slot 2 stands
        ld d,a
        ld a,16
.l:     ex af,af'
        ld bc,16
        ld a,CLEAR
        push de
        ldirx
        pop de
        inc d
        ex af,af'
        dec a
        jr nz,.l
.no:    pop hl
        pop bc
        inc hl
        djnz .c
        ld a,c
        add a,16
        ld c,a
        cp 176
        jr nz,.r
        nextreg 0x52,WORK
; slot 6 as port 0x7FFD has it: the page before slot 7's
p_slot6: ld a,0x57                              ; not-address: NextReg number
        call p_nr
        dec a
        nextreg 0x56,a
        ret

; a scene with a boss: LA copied to LB and LM, nothing stands on them
p_twice:
        ld b,6
        ld c,LA
.p:     ld a,c
        nextreg 0x52,a
        add a,LB - LA
        call .copy
        ld a,c
        add a,LM - LA
        call .copy
        inc c
        djnz .p
        ld de,B_STATE
        ld b,2 * 6
.s:     push bc
        ld hl,p_nobox
        ld bc,6
        ldir
        pop bc
        djnz .s
        nextreg 0x52,WORK
        nextreg 0x53,TAB
        ret
.copy:  push bc
        nextreg 0x53,a
        ld hl,0x4000                            ; not-address: where slot 2 stands
        ld de,0x6000                            ; not-address: where slot 3 stands
        ld bc,0x2000
        ldir
        call hlib_pace_tick
        pop bc
        ret

; the scene's enemies and flower: their colours, both sets
p_colours:
        nextreg 0x56,COLPG
        ld a,(SITE_LOCAL_DATA_SCENE_NUMBER)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,T_SCN + 4
        ld a,2 * 16                             ; not-address: palette offsets
        ld de,0xC000 + C_ENEMY                  ; not-address: where slot 6 stands
        call .set
        ld a,3 * 16                             ; not-address: the second set's palette offset
        ld de,0xC000 + C_ENEMY                  ; not-address: where slot 6 stands
        call .set
        ld a,O_FLOWER * 16
        ld de,0xC000 + C_FLOWER                 ; not-address: where slot 6 stands
        call .set
        jr p_slot6
.set:   ld c,(hl)                               ; HL -> a kind; the next
        inc hl
        push hl
        bit 7,c
        jr z,.k
        ld c,6                                  ; not-address: none: the platform in front of a boss stands behind the flowers
        cp O_FLOWER * 16
        jr nz,.x
.k:     ex af,af'
        ld a,c                                  ; x 32
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de
        ex af,af'
        ld c,a
        nextreg 0x43,0x20
        call .put
        add hl,C_DIM - 32
        ld a,c
        nextreg 0x43,0x60
        call .put
.x:     pop hl
        ret
.put:   nextreg 0x40,a
        ld b,32
.b:     ld a,(hl)
        inc hl
        nextreg 0x44,a
        djnz .b
        ret

; ---- every change of screens: after the sprites -------------------------------------------------------------------------------------------
p_show: ld a,(V_STATE)
        cp 3
        ret nz
        ld a,(V_BOSS)
        or a
        jr z,p_panel
        ld a,(V_DREW)
        or a
        call z,p_none                           ; the game drew no boss
        ld a,(V_DREW)
        or a
        jr z,p_panel
        xor a
        ld (V_DREW),a
        ld a,(V_BUF)
        xor 1
        ld (V_BUF),a
        ld a,LA / 2
        jr z,.a
        ld a,LB / 2
.a:     nextreg 0x12,a

; the panel: the game's own screen says what it shows. Digits by their dots, the letters E X T R A by their colour
p_panel:
        nextreg 0x52,10                         ; not-address: the game's first screen, bank 5
        ld de,N_NEW
        ld hl,p_digits
        ld b,16
.d:     push bc
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        push hl
        call p_digit                            ; BC = a cell -> A = 0 to 9, 10 something else
        pop hl
        ld (de),a
        inc de
        pop bc
        djnz .d
        ld hl,0x5AC0                            ; not-address: row 22's colours
        call .five
        ld l,0xDB                               ; not-address
        call .five
        ld hl,N_NEW
        ld de,N_SEEN
        ld b,26
.c:     ld a,(de)
        cp (hl)
        jr nz,.draw
        inc hl
        inc de
        djnz .c
        nextreg 0x52,WORK
        ret
.five:  ld b,5
.f:     ld a,(hl)
        inc hl
        and 6                                   ; blue: not lit
        jr z,.o
        ld a,1
.o:     ld (de),a
        inc de
        djnz .f
        ret
.draw:  ld hl,N_NEW
        ld de,N_SEEN
        ld bc,26
        ldir
        nextreg 0x53,PANPG
        nextreg 0x52,LA + 5
        call p_bardraw
        nextreg 0x52,LB + 5
        call p_bardraw
        nextreg 0x53,TAB
        nextreg 0x52,WORK
        ret
; the cells with a digit, bank 5's screen at slot 2: girl 1's lives, girl 2's, the scores, the scene
P_ROW22   EQU 0x50C0                            ; not-address: the screen's text rows 22 and 23 as slot 2 shows them
P_ROW23   EQU 0x50E0                            ; not-address: the same, row 23
p_digits: DW P_ROW22 + 11, P_ROW22 + 20
        DW P_ROW23 + 6, P_ROW23 + 7, P_ROW23 + 8, P_ROW23 + 9, P_ROW23 + 10, P_ROW23 + 11
        DW P_ROW23 + 20, P_ROW23 + 21, P_ROW23 + 22, P_ROW23 + 23, P_ROW23 + 24, P_ROW23 + 25
        DW P_ROW23 + 15, P_ROW23 + 16

p_digit: push de
        ld hl,SITE_LOCAL_DATA_DIGITS
        ld e,0
.n:     push bc
        push hl
        ld d,8
.l:     ld a,(bc)
        cp (hl)
        jr nz,.no
        inc hl
        inc b
        dec d
        jr nz,.l
.no:    pop hl
        pop bc
        jr z,.is
        add hl,8
        inc e
        ld a,e
        cp 10
        jr nz,.n
.is:    ld a,e
        pop de
        ret

; slot 2: the page with lines 160 to 191 of a picture, slot 3: PANPG
p_bardraw:
        ld hl,0x6000                            ; not-address: slot 3: the panel without digits
        ld de,0x5000                            ; not-address: line 176 of the picture
        ld bc,0x1000
        ldir
        ld hl,N_SEEN
        ld b,2
        ld de,0x5158                            ; not-address: line 177, column 88
.a:     push de
        call .digit
        pop de
        ld e,160
        djnz .a
        ld b,6
        ld de,0x5830                            ; not-address: line 184, column 48
        call .digits
        ld b,6
        ld de,0x58A0                            ; not-address: line 184, column 160
        call .digits
        ld b,2
        ld de,0x5878                            ; not-address: line 184, column 120
        call .digits
        ld de,0x5000                            ; not-address: line 176 of the picture
        call .letters
        ld de,0x50D8                            ; not-address: line 176, column 216
.letters:
        ld c,0
.x:     ld a,(hl)
        inc hl
        or a
        push hl
        push de
        push bc
        jr z,.nc2
        ld l,0
        ld a,c                                  ; x 128
        srl a
        rr l
        add a,high (0x6000 + N_LIT)             ; not-address: slot 3; N_LIT ends on 0x80
        ld h,a
        ld a,l
        add a,low N_LIT
        ld l,a
        jr nc,.nc
        inc h
.nc:    ld b,16
        call .glyph
.nc2:   pop bc
        pop de
        pop hl
        ld a,e
        add a,8
        ld e,a
        inc c
        ld a,c
        cp 5
        jr nz,.x
        ret
.digits: push de
        call .digit
        pop de
        ld a,e
        add a,8
        ld e,a
        djnz .digits
        ret
; HL -> a digit's number, the next; DE = its place
.digit: ld a,(hl)
        inc hl
        cp 10
        ret nc
        push hl
        push bc
        ld l,0                                  ; x 64
        srl a
        rr l
        srl a
        rr l
        add a,high (0x6000 + N_DIGIT)           ; not-address: where slot 3 stands
        ld h,a
        ld b,8
        call .glyph
        pop bc
        pop hl
        ret
; B lines of eight dots from HL to DE, see-through ones left out
.glyph: ld c,b
.g:     push de
        ld b,8
.p:     ld a,(hl)
        inc hl
        inc a
        jr z,.t
        dec a
        ld (de),a
.t:     inc e
        djnz .p
        pop de
        inc d
        dec c
        jr nz,.g
        ret

; ---- the dissolve -------------------------------------------------------------------------------------------------------------------------
; The screen on show kept in SAVEPG and filled; over all, its set dots see-through
p_fade: call p_keep
        ld a,(0x5800)                           ; not-address: the first cell's colours
        and 0x40
        ld a,0x22                               ; not-address: the second ULA colours, the others' first
        jr nz,.lit
        ld a,0x2E                               ; not-address: all second
.lit:   nextreg 0x43,a
        nextreg 0x1C,4
        nextreg 0x1A,0
        nextreg 0x1A,255
        nextreg 0x1A,0
        nextreg 0x1A,175
        nextreg 0x15,0x11                       ; the screen over sprites over Layer 2
        nextreg 0x52,10                         ; not-address: bank 5
        nextreg 0x53,11                         ; not-address
        ret
p_keep: call p_shown
        nextreg 0x52,a
        nextreg 0x53,SAVEPG
        ld hl,0x4000                            ; not-address: where slot 2 stands
        ld de,0x6000                            ; not-address: where slot 3 stands
        ld bc,HW_SCREEN_SIZE
        ldir
        ld hl,0x4000                            ; not-address: where slot 2 stands
        ld de,0x4001                            ; not-address: where slot 2 stands
        ld (hl),255
        ld bc,0x17FF
        ldir
        ret
; -> A = the first page of the screen on show
p_shown: ld a,(SITE_LOCAL_SCREEN_SHOWN + 1)
        and 8
        ld a,10
        ret z
        ld a,14
        ret
; ... and back; the panel alone on show. Slot 2: WORK, slot 3: TAB
p_faded: call hide
        call p_bar
        nextreg 0x43,0x20
; the dots the game left of the screen kept. HL, DE behind them
p_back: call p_shown
        nextreg 0x52,a
        nextreg 0x53,SAVEPG
        ld hl,0x6000                            ; not-address: where slot 3 stands
        ld de,0x4000                            ; not-address: where slot 2 stands
        ld bc,HW_SCREEN_SIZE
.b:     ld a,(de)
        and (hl)
        ld (de),a
        inc hl
        inc de
        dec bc
        ld a,b
        or c
        jr nz,.b
        ret

        INCLUDE "rod_land_boss.asm"
        INCLUDE "rod_land_pages.asm"

; video lines, a word a scene (rod_land_painted.py WAITS)
p_times: DS 2 * NSCENES
p_end:
        ASSERT p_end <= 0x2000                  ; not-address: the page

        SAVEBIN "rodland_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "rodland_page.bin",0,p_end      ; not-address: PAINTPG

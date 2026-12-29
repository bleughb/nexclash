; Test harness for the shared smooth scrolling (asm/lib/glide.asm), run on a simulator by nexclash/glidecheck.py selfcheck. Not a game:
; one sprite a figure, the hero is figure 0. Also the smallest example of what a game must define.
; -DGL_LAYER2: with Layer 2; -DGT_FOUR: steps of 4 pixels in 5 frames, as a game with a finer step; -DGT_THREE: in 3 frames, GT_TWO: in 2;
; -DGL_HALF: half pixels; -DGL_OWN=16: a figure whose first byte is above 1 goes its own way, the byte is its number;
; -DGT_SLOTS: every sprite of a list has a picture of its own (one byte: V_STAMP XOR its Y), in a slot that GL_MARK says is free.
        DEVICE ZXSPECTRUMNEXT
        INCLUDE "glide_setup.asm"
V_HERO  EQU 0xD000              ; 2: twice the hero's place
V_SLOW  EQU 0xD002              ; 2: lines between the two parts of a list
V_LATE  EQU 0xD004              ; 2: lines a step's list comes too late
V_L2    EQU 0xD006              ; Layer 2's scroll at rest
V_NF    EQU 0xD007              ; figures
V_STAMP EQU 0xD008
FIGS    EQU 0xD020              ; 1: the hero, X (word, sprite places), Y
GL_STATE EQU 0xC000
GL_N    EQU 0xC020
GL_NSHOW EQU 0xC021
GL_PEND EQU 0xC022
GL_NPEND EQU 0xC023
GL_MARK EQU 0xC100
GL_RXL  EQU 0xC200
GL_CBUF EQU 0xC800
GL_OWS  EQU 0xC400
GL_FAR EQU 11
GL_NR68 EQU 8                   ; not-address: any bit beside bit 2: it must stay as it is
GL_BANDT EQU 23
GL_BANDB EQU 183
        IFDEF GT_THREE
GL_NMIN EQU 3
GL_EDGE EQU 6
        ELSE
        IFDEF GT_TWO
GL_NMIN EQU 2
GL_EDGE EQU 6
        ELSE
        IFDEF GT_FOUR
GL_NMIN EQU 5
GL_EDGE EQU 5
        ELSE
GL_NMIN EQU 8
GL_EDGE EQU 9
        ENDIF
        ENDIF
        ENDIF
GL_HERO_MAX EQU 12
GL_HERO_SWING EQU 2
GL_LINE EQU gt_line
GL_AGAIN EQU gt_lay
        MACRO GL_HERO_AT
        ld hl,(V_HERO)
        scf
        ret
        ENDM
        MACRO GL_IS_HERO
        ld a,(hl)
        or a
        jr z,gl_whose.w
        ENDM
        MACRO GL_GOES
        ENDM
        MACRO GL_SHOWN
        ENDM
        MACRO GL_WAITS
        ld hl,(V_SLOW)
        call gt_wait
        ENDM
        MACRO GL_PAY
        ENDM
        MACRO GL_COST
        ENDM
        MACRO GL_STEP_IN
        ld a,(V_L2)
        ENDM
        MACRO GL_STEP_OUT
        ENDM

        ORG 0x8000
gt_setup:
        GL_SETUP 8,247,0,191
        jp gl_cut

; C = the way
gt_step: ld hl,(V_LATE)
        call gt_wait
        jp gl_step

gt_list: push ix
        call gl_begin
gt_lay: ld a,(V_NF)
        ld b,a
        ld hl,FIGS
.f:     push bc
        push hl
        IFDEF GL_OWN
        ld a,(hl)
        cp 2
        jr c,.who
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        dec hl
        dec hl
        ex de,hl
        call gl_own
        ex de,hl
        jr .laid
.who:
        ENDIF
        call gl_whose
.laid:  inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld b,(hl)
        ex de,hl
        call gl_place
        jr nc,.out
        ld d,a                                  ; attribute 3: only X bit 8 here
        COP 0x35
        ld a,c
        COPA
        COP 0x36
        ld a,b
        COPA
        COP 0x37
        ld a,d
        COPA
        COP 0x78
        IFDEF GT_SLOTS
        ld hl,GL_MARK                           ; a free slot, its picture, the mark: in the list being made
.slot:  ld a,(hl)
        or a
        jr z,.free
        inc l
        jr .slot
.free:  set 2,(hl)
        ld a,l
        push bc
        ld bc,0x303B
        out (c),a
        ld a,(V_STAMP)
        pop de
        push de
        xor d
        out (0x5B),a
        pop bc
        ld a,l
        or 0x80
        COPA
        ELSE
        COP 0x80
        ENDIF
        ld hl,GL_N
        inc (hl)
        ld d,0
        call gl_note
.out:   pop hl
        ld bc,4
        add hl,bc
        pop bc
        dec b
        jp nz,.f
        call gl_most                            ; what was on show and is no more
        ld hl,GL_N
        sub (hl)
        jr c,.end
        jr z,.end
        ld b,a
.h:     COP 0x78
        COP 0
        djnz .h
.end:   jp gl_tail

; HL lines, at 28 MHz about 1792 T each. AF, HL lost
gt_wait: ld a,h
        or l
        ret z
        push bc
.l:     ld b,136
.t:     djnz .t
        dec hl
        ld a,h
        or l
        jr nz,.l
        pop bc
        ret

gt_line: ld bc,0x243B
        ld a,0x1E
        out (c),a
        inc b
        in a,(c)
        and 1
        ld d,a
        dec b
        ld a,0x1F
        out (c),a
        inc b
        in a,(c)
        ret

HW_PORT_NEXT_REG_SELECT EQU 0x243B
        INCLUDE "glide.asm"
gt_end:
        SAVEBIN "glide.bin",0x8000,gt_end - 0x8000

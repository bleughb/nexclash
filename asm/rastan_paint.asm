; Rastan: what a paint file adds to the hooks (nexclash/rastan.py dress_figures puts it in; a build with no painting has none of it).
; Each kind of figure gets a colour for its body (the black lines and dots inside), its inside (the coloured part) and its outline (the black dots
; with a clear dot beside them: the picture's own rim of paper; of a small object the dots put round it), and the outline can be left out.
;
; The hooks make a pattern from two bits a dot: not clear, and coloured. Coloured and clear at once never comes up there: here it means the outline,
; and the table that makes the patterns gives it entry 3. The three bytes of code that pick the coloured dots become a call of one of three routines.
;
; It stands in the two gaps of the hooks' page: the tables behind the sprites' attributes, the code behind the start-up code's register block.
; `links` has the bytes it changes in the hooks: where, how many, the bytes that are there, the bytes instead.
        INCLUDE "rastan_hooks.asm"
KINDS      EQU 16

        ORG free_a
paint_a:
p_lined:  ds KINDS                              ; NOP: with its outline; AND E: without
p_bodies: ds KINDS * 2                          ; RRRGGGBB, B of every kind's body (the inside's are in `colours`)
p_rims:   ds KINDS * 2                          ; of its outline
paint_a_end:
        ASSERT paint_a_end <= PIX

        ORG regblock + 96
paint_b:
; ---- a picture: which routine picks its dots. In place of the choice in `one`
p_one:  ld a,(g_kind)
        ld hl,p_lined
        add hl,a
        ld a,(hl)
        ld (p_off),a
        ld hl,p_ring
        ld a,(v_dot)
        or a
        jr nz,.set                              ; a small object
        ld hl,p_ink
        ld a,(g_how)
        rrca
        jr c,.set
        ld hl,p_paper
.set:   ld a,0xCD                               ; CALL
        ld (byte.how),a
        ld (byte.how + 1),hl
        jp one.tiles

; 8 dots: A the ink, C not clear, E no clear dot beside it -> A the coloured ones and the outline, C not clear and not the outline. D, E lost
p_ring: ld e,a                                  ; a small object: all but its ink is the outline
        ld a,c
        jr p_tail
p_ink:  ld d,a                                  ; the ink takes the colour, the paper inside is black
        or e
        and c
        ld e,a
        xor c
        or d
        jr p_tail
p_paper:
        ld d,a                                  ; the paper inside takes the colour, the ink is black
        or e
        and c
        ld e,a
        ld a,d
        cpl
        and c
p_tail: ld c,e
p_off:  nop                                     ; AND E: the outline's dots clear
        ret

; ---- the set-up
p_dot:  ld a,2                                  ; the entry of a dot: bit 3 of C coloured, bit 7 not clear. NZ: A is it
        bit 3,c
        ret z
        bit 7,c
        ret nz
        inc a
        ret
p_body: push af                                 ; the body's colour of the kind at HL in `colours`
        push hl
        add hl,p_bodies - colours
        call p_put
        pop hl
        pop af
        ret
p_rim:  push hl                                 ; the outline's of the kind before HL, and the end of the round this stands in
        add hl,p_rims - colours - 2
        call p_put
        pop hl
        pop af
        add a,16
        jp setup.rim + 3
p_put:  ld a,(hl)
        inc hl
        nextreg 0x44,a
        ld a,(hl)
        nextreg 0x44,a
        ret
paint_b_end:
        ASSERT paint_b_end <= planes_at

        ORG HW_SCREEN                            ; outside the page: nothing of it is in a build
links:  dw one.how, 3
        ld a,(g_how)
        jp p_one
        dw setup.dot, 4
        ld a,2
        bit 3,c
        call p_dot
        nop
        dw setup.k + 3, 8
        nextreg 0x44,0
        nextreg 0x44,0
        call p_body
        ds 5
        dw setup.rim, 3
        pop af
        add a,16
        jp p_rim
links_end:

        SAVEBIN "rastan_paint_a.bin", paint_a, paint_a_end - paint_a
        SAVEBIN "rastan_paint_b.bin", paint_b, paint_b_end - paint_b
        SAVEBIN "rastan_links.bin", links, links_end - links

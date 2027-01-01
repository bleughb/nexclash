; Rastan painted: the pages outside play (included by rastan_scene.asm, in the page at slot 0).
;
; The title, the page after a castle and the end are pictures of 256 by 192 in the pack, as part 13, numbers 0 to 2: each one entry, 6 streams behind its
; 256 colours, 196 to 255 the letters'. It is read into Layer 2's first picture when it is to be shown; nothing of it is kept but its colours (PN_STORE).
; The original goes on drawing its own page, which Layer 2 covers: if the pack has not got the picture, that is what is seen.
; The title stays on show while the next part is read behind it. The menu's lines and the texts at the end are the game's own, in painted letters.
PG_PART EQU 13

; p_page: the page E (0 the title, 1 after a castle, 2 the end) on show, with v_page, or nothing. Everything but IX, IY lost
p_page: ld a,(opt_scene)
        or a
        ret z
        push de
        call pn_get                             ; the letters
        pop de
        ld a,(pn_there)
        dec a
        jr nz,.no
        set 7,e
        nextreg 0x53,READER
        push de
        call nxb_run
        pop de
        ld a,(pg_held)
        cp e
        jr nz,.no
        push de
        nextreg 0x54,NXB_BUF                    ; its colours
        nextreg 0x55,PN_AT + 2 * PN_STORE
        ld hl,W4 + RS_HEAD
        ld de,W5 + PN_FREE + PN_STORE_AT
        ld bc,512
        ldir
        ld hl,0xBF00                            ; not-address: lines 0 to 191
        call sc_layer
        xor a
        ld (v_l2y),a
        ld (v_fade),a
        ld c,a
        ld d,a
        call p_colours
        pop de
        ld a,e
        and 3
        inc a
        ld (v_page),a
        cp 3
        jr nz,.on
        ld hl,SITE_LOCAL_TEXT_QUEST
        ld a,(v_from)
        cp low (SITE_LOCAL_CREDITS_HERO + 3)
        jr nz,.text
        ld hl,SITE_LOCAL_TEXT_CREDITS
.text:  call sc_slots
        call pn_list
.on:    call sc_slots
        jp pn_on
.no:    call sc_slots
        ld a,(v_page)                           ; the end was on show, and cannot be read again
        or a
        ret z
        xor a
        ld (v_page),a
        ld (v_fade),a                           ; the letters had faded, he has not
        jp none

; p_colours: the page's colours from number D on, C off each. Slot 4 the game's own after it
p_colours:
        nextreg 0x54,PN_AT + 2 * PN_STORE
        ld hl,W4 + PN_FREE + PN_STORE_AT
        nextreg 0x43,0x10
        call sc_pal
        nextreg 0x43,0
        nextreg 0x54,4
        ret

; p_hero: the hero with the axe comes. On a painted page he is in the picture; else his sprites, with the colours on
p_hero: ld hl,(v_from)
        ld a,h
        cp high SITE_LOCAL_CASTLE_DONE
        jr nz,.title
        ld e,1
        ld a,l
        cp low (SITE_LOCAL_CREDITS_HERO + 3)
        jr z,.end
        ld a,(SITE_LOCAL_PART_CASTLE + 1)
        cp 6                                    ; the last castle
        jr nz,.go
.end:   inc e
.go:    call p_page
        jr .is
.title: ld a,(v_page)
        dec a
        jr nz,.is
        ld hl,(v_for)
        ld de,SITE_LOCAL_MENU_ENTRY + 3
        or a
        sbc hl,de
        jr nz,.is
        ld (pm_was),a                           ; 0: no line was drawn yet
        call p_menu
.is:    ld a,(v_page)
        or a
        ret nz
        ld a,(opt_colour)
        or a
        ret z
        jp s_title

; p_menu: the menu's lines, when they are new or another one is lit
p_menu: ld hl,SITE_LOCAL_TEXT_MENU
        ld a,(hl)                               ; the colours of its first three lines, 3 or 5: a number for each way
        add hl,PM_LINE
        add a,a
        add a,(hl)
        add hl,PM_LINE
        add a,a
        add a,(hl)
        ld hl,pm_was
        cp (hl)
        ret z
        ld (hl),a
        ld a,6
        ld (pn_list.turn + 1),a
        ld hl,SITE_LOCAL_TEXT_MENU
        call pn_list
        xor a
        ld (pn_list.turn + 1),a
        nextreg 0x52,10
        nextreg 0x54,4
        ret
PM_LINE EQU 13                                  ; from one of these lines to the next

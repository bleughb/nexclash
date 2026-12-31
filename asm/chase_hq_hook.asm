; Chase H.Q., the page of the alternate ROM, 0x2000 to 0x3FFF, in place of Sinclair's: the game reads nothing there, and its writes there are lost as
; before. The start-up's end, and the doors: the game's main loop has a CALL for each part of an update; with a line of the menu on, those CALLs
; come here. Nothing here is ever written: the numbers are in the work page, at slot 0 while a door is open.
        ORG 0x2000
        ; the doors come first: this page is the alternate ROM's as well, and a door may be opened there when the game's paging has put that back
        jp boot_resume
door_ret: ret
door:   nextreg 0x51,PG_HOOK                    ; the game's paging puts the ROM back there
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        ex af,af'
        push af
        ex af,af'
        exx
        push bc
        push de
        push hl
        exx
        nextreg 7,3
        nextreg 0x52,PG_CODE
        nextreg 0x53,PG_CODE + 1
        call tick
        nextreg 0x52,10
        nextreg 0x53,11
        exx
        pop hl
        pop de
        pop bc
        exx
        ex af,af'
        pop af
        ex af,af'
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ld a,(g_speed)
        nextreg 7,a
        pop af
        ld a,(g_a)
        ret
say_to: jp 0x8136
say_no: call 0x8091                             ; Arcade speech: the game's own samples stay out
        xor a
        ret
; ---- a pad beside the game's own keys, in every build. PAD stands for AND 3, CP 3 at 0xA0FB: E = the keys, 7 quit, 6 pause, 5 turbo, 4 the gear, and up, down,
; left, right as port 0x1F has them. Start pauses, the second and the third button are the turbo
pad:    in a,(0x1F)
        ld c,a
        inc a
        jr z,.no                                ; nothing answers there
        ld a,c
        and 3
        cp 3
        jr z,.no                                ; left and right at once: no pad
        ld a,c
        and 0x0C
        cp 0x0C
        jr z,.no
        ld a,c
        and 0x1F
        or e
        ld e,a
        ld a,c
        and 0x60
        jr z,.t
        set 5,e
.t:     bit 7,c
        jr z,.no
        set 6,e
.no:    ld a,e
        and 3
        cp 3
        ret
; the title and the demonstration wait for ENTER until the controls have been chosen once: here the gear's button does it too
pad_enter: ld a,(0x8001)
        or a
        jr nz,.key
        in a,(0x1F)
        inc a
        jr z,.key
        dec a
        and 0x10
        ld a,0xFE
        ret nz
.key:   ld a,(kept)
        or a
        jr nz,.kept
        ld a,0xBF
        in a,(0xFE)
        ret
.kept:  xor a                                   ; ENTER while the painting was still coming from the card: now
        ld (kept),a
        ld a,0xFE
        ret
; and on the page of the controls, once it is let go: key 4, the keyboard, beside which the pad goes on working. The byte behind the CALL, which does
; nothing, says how far it is: 0 not let go yet since the page is there, 0x40 up, 0x49 down
pad_four: ex (sp),hl
        ld a,0xF7
        in a,(0xFE)
        or 0xE0
        cp 0xFF
        jr nz,.zero                             ; a key
        in a,(0x1F)
        inc a
        jr z,.up
        dec a
        and 0x10
        jr z,.up
        ld a,(hl)
        or a
        jr z,.none
        ld (hl),0x49
        jr .none
.up:    ld a,(hl)
        cp 0x49
        ld a,0xF7
        jr z,.zero
        ld (hl),0x40
.none:  ld a,0xFF
        ex (sp),hl
        ret
.zero:  ld (hl),0
        ex (sp),hl
        ret
pad_end:                                        ; from PAD on it can lie anywhere
; ---- the doors. DOOR n, address: door n stands for the game's CALL of that address
        MACRO DOOR n_, to_
        nextreg 0x50,PG_WORK
        ld (g_a),a
        ld a,n_
        ld (g_sp),sp
        ld sp,w_stack
        call door                               ; every register comes back as it was, SP and the ROM follow here
        ld sp,(g_sp)
        nextreg 0x50,255
        jp to_
        ENDM
DOORLEN EQU 30                                  ; not-address
D_AY_AT: DOOR D_AY,door_ret                     ; the game's writes to its AY
D_NOISE_AT: DOOR D_NOISE,door_ret               ; its noises
D_SAY_AT: DOOR D_SAY,say_to                     ; what it says itself
D_PAUSE_AT: DOOR D_PAUSE,0x83BB                 ; its pause
doors_at:
        DOOR 0,0x8903                           ; the loop's first part: the noises
        DOOR 1,0xA0D6
        DOOR 2,0x8A57                           ; what the game does by itself: the arrest, the stage's end
        DOOR 3,0xB063
        DOOR 4,0xCD3A
        DOOR 5,0xB9F4
        DOOR 6,0xC452
        DOOR 7,0xA579
        DOOR 8,0xADA0
        DOOR 9,0x8F5F
        DOOR 10,0xB318
        DOOR 11,0x9CC2
        DOOR 12,0xBC3E                          ; the numbers of an update are done: the game shows its picture
        DOOR 13,0xBB69
        DOOR 14,0x8014                          ; a stage is loaded: out of the loop
        DOOR 15,0x83BB                          ; the drive after the arrest, in a loop of its own
        DOOR 16,0x81AA                          ; the pages: the menu, the names
        DOOR 17,0x81AA
        DOOR 18,0x852A                          ; the drive on the title: an update, and its picture
        DOOR 19,0xBC3E
        DOOR 20,0xBDFB                          ; the drive that is over: the same
        DOOR 21,0xBC3E
        DOOR 22,0x865A                          ; the briefing: the same
        DOOR 23,0xBC3E
DOORS   EQU 24                                  ; not-address
doors_end:
        ASSERT doors_end - doors_at == DOORS * DOORLEN
        ; the pages: chase_hq_screens.asm. Interrupts are on there: they wait while a door is open, and are what they were behind it
        ; -> A = 1: the interrupts were on; they are off, and the work page is at slot 0
page_in: ld a,i                                 ; read again if it says off: an interrupt on the read itself says so too
        jp pe,.on
        ld a,i
.on:    di
        nextreg 0x50,PG_WORK
        ld a,0
        ret po
        inc a
        ret
        MACRO DOORP n_, to_
        push af
        call page_in
        ld (g_iff),a
        pop af
        ld (g_a),a
        ld a,n_
        ld (g_sp),sp
        ld sp,w_stack
        call door
        ld sp,(g_sp)
        push af
        ld a,(g_iff)
        nextreg 0x50,255
        rrca
        jr nc,.stay
        pop af
        ei
        jp to_
.stay:  pop af
        jp to_
        ENDM
P_TITLE_AT: DOORP D_SCR,0xC8A9                  ; the title begins
P_NAMES_AT: DOORP D_SCR,0xC890                  ; the names
P_KEYS_AT: DOORP D_SCR,0xFE7F                   ; the keys
P_LOGO_AT: DOORP D_SCR + 1,0xFDA4               ; the title's name is there
P_IRQ_AT: DOOR D_SCR + 2,0xF8AD                 ; the interrupt itself
P_END_AT: DOORP D_SCR + 4,0x6099                ; the end begins
P_ENDF_AT: DOORP D_SCR + 5,0xF340               ; every frame of it
        ; ---- the end of the start-up: registers as the game's, the printer buffer still holds the start-up's own code
boot_resume: di
        nextreg 0x50,PG_WORK
        ld (0x0400),sp
        ld sp,w_stack - 32                      ; the doors' saved registers lie above: N_READY uses their places
        push af
        push bc
        push de
        push hl
        push ix
        push iy
        ex af,af'
        push af
        ex af,af'
        exx
        push bc
        push de
        push hl
        exx
        nextreg 7,3
        ld hl,printer_saved
        ld de,0x5B00
        ld bc,256
        ldir
        ld hl,cfg_painted
        ld b,5
        xor a
.any:   or (hl)
        inc hl
        djnz .any
        or a
        jp z,.plain                             ; every line off: nothing else happens, and nothing of this is seen again
        ld hl,cfg_painted                       ; what is on goes to the work page: the start may have to do without some of it
        ld de,g_paint
        ld bc,5
        ldir
        ; are there 2 MB?
        nextreg 0x57,PG_LAST
        ld hl,0xE000                            ; not-address: slot 7
        ld a,0x55
        ld (hl),a
        cp (hl)
        jr nz,.small
        cpl
        ld (hl),a
        cp (hl)
        ld a,PG_TUNE2
        jr z,.big
.small: xor a
        ld (g_paint),a
        ld (g_say),a
        ld a,PG_TUNE1
.big:   ld (p_tune),a
        nextreg 0x52,PG_CODE
        nextreg 0x53,PG_CODE + 1
        call start0
        ld a,(cfg_painted)
        or a
        call nz,dark                            ; the original's title is not to be seen
        nextreg 0x57,PG_READ
        ld hl,PACKNAME                          ; the loader writes the pack's name where Enhanced colours, a build of its own, has nothing
        ld de,nxb_path
        ld bc,0x0100
        ldir
        call tunes_in                           ; Atari ST music: it waits where Layer 2's picture is going to be
        ld a,(g_paint)
        ld hl,g_say
        or (hl)
        jr z,.none
        ; the pages' code from its place in the file, where the picture is going to be, to where the pack lies
        nextreg 0x56,PG_SET
        nextreg 0x57,PG_SCR
        ld hl,0xC000                            ; not-address: slot 6
        ld de,0xE000                            ; not-address: slot 7
        ld bc,0x2000
        ldir
        nextreg 0x56,PG_SET + 2                 ; Arcade speech's, too
        nextreg 0x57,PG_SPK
        ld h,0xC0                               ; not-address
        ld d,0xE0                               ; not-address
        ld b,0x20                               ; not-address
        ldir
        ; the pack from the card. The card's calls want the 48K's ROM, not the 128K's, and bank 5 in slots 2 and 3
        ld de,1                                 ; first what the title needs, and it is there after a second
        call card
        jr z,.lost
        ld a,(g_paint)
        or a
        call nz,title_up
        ld de,0                                 ; then the rest, while a bar under it grows
        call card
        jr nz,.none
        ld a,(g_paint)
        or a
        call nz,title_down
        jr .lost1
.lost:  ld a,(g_paint)
        or a
        call nz,as_was
.lost1: xor a                                   ; no pack, or a bad one: the game stays as it is
        ld (g_paint),a
        ld (g_say),a
.none:  ld a,(g_paint)
        ld hl,g_moves                           ; Enhanced movement without the painting: there is no such thing
        and (hl)
        ld (hl),a
        ld hl,g_paint
        ld b,5
        xor a
.left:  or (hl)
        inc hl
        djnz .left
        or a
        jr z,.nothing
        nextreg 0x54,PG_HOOK                    ; this page as memory: it stays in slot 1 from now on, and what is to be played lies in it
        ld hl,0x2000
        ld de,0x8000                            ; not-address: slot 4
        ld bc,0x2000                            ; not-address
        ldir
        nextreg 0x51,PG_HOOK
        ld a,(g_enter)
        ld (kept),a
        nextreg 0x52,PG_CODE
        nextreg 0x53,PG_CODE + 1
        call start
.nothing: nextreg 0x52,10
        nextreg 0x53,11
        nextreg 0x54,4
        nextreg 0x55,5
        nextreg 0x56,0
        nextreg 0x57,1
.plain: nextreg 7,0                             ; speed: start-up
        exx
        pop hl
        pop de
        pop bc
        exx
        ex af,af'
        pop af
        ex af,af'
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
boot_r: ld a,0                                  ; R as it was, less the seven fetches that follow
        ld r,a
        pop af
        ld sp,(0x0400)
        nextreg 0x50,255
boot_iff: ei
boot_jump: jp 0
regblock: ds 20,0                               ; the start-up's
printer_saved: ds 256,0
; the menu's lines: 1 is on
cfg_painted: db 0
cfg_moves:   db 0
cfg_music:   db 0
cfg_speed:   db 0
cfg_speech:  db 0
kept: db 0                                      ; ENTER was pressed too early (this page as memory; in the ROM it stays 0)

        ASSERT $ <= 0x2800
        INCLUDE "chase_hq_start.asm"
hook_end:
        ASSERT hook_end <= 0x3000               ; not-address: with Arcade speech the DMA's samples begin there

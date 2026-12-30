; Chase H.Q., the page of the alternate ROM, 0x2000 to 0x3FFF, in place of Sinclair's: the game reads nothing there, and its writes there are lost as
; before. The start-up's end, and the doors: the game's main loop has a CALL for each part of an update; with a line of the menu on, those CALLs
; come here. Nothing here is ever written: the numbers are in the work page, at slot 0 while a door is open.
        ORG 0x2000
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
        ld a,(cfg_painted)
        or a
        jp z,.plain                             ; every line off: nothing else happens, and nothing of this is seen again
        ; the pages' code from its place in the file, where the picture is going to be, to where the pack lies
        nextreg 0x50,PG_WORK
        nextreg 0x56,PG_SET
        nextreg 0x57,PG_SCR
        ld hl,0xC000                            ; not-address: slot 6
        ld de,0xE000                            ; not-address: slot 7
        ld bc,0x2000
        ldir
        ; the pack from the card. The card's calls want the 48K's ROM, not the 128K's, and bank 5 in slots 2 and 3
        nextreg 0x8E,3
        nextreg 0x50,PG_WORK                    ; (the ROM's register puts the ROM into slots 0 and 1)
        nextreg 0x57,PG_READ
        call PACKRUN
        nextreg 0x8E,0
        nextreg 0x50,PG_WORK
        ld a,(j_ok)
        or a
        jr z,.none                              ; no pack, or a bad one: the game stays as it is
        nextreg 0x54,PG_HOOK                    ; this page as memory: it stays in slot 1 from now on, and what is to be played lies in it
        ld hl,0x2000
        ld de,0x8000                            ; not-address: slot 4
        ld bc,0x2000                            ; not-address
        ldir
        nextreg 0x51,PG_HOOK
        nextreg 0x52,PG_CODE
        nextreg 0x53,PG_CODE + 1
        call start
.none:
        nextreg 0x52,10
        nextreg 0x53,11
        nextreg 0x54,4
        nextreg 0x55,5
        nextreg 0x56,0
        nextreg 0x57,1
.plain: nextreg 7,0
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
DOORS   EQU 22                                  ; not-address
        DOOR D_AY,door_ret                      ; the game's writes to its AY
        DOOR D_NOISE,door_ret                   ; its noises
doors_end:
        ASSERT doors_end - doors_at == (DOORS + 2) * DOORLEN
        ; the pages: chase_hq_screens.asm. Interrupts are on there: they wait while a door is open, and are what they were behind it
        MACRO DOORP n_, to_
        push af
        ld a,i
        di
        nextreg 0x50,PG_WORK
        ld a,0
        jp po,.off
        inc a
.off:   ld (g_iff),a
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
P_MON_AT: DOORP D_SCR + 3,0xBC3E                ; the monitor
P_END_AT: DOORP D_SCR + 4,0x6099                ; the end begins
P_ENDF_AT: DOORP D_SCR + 5,0xF340               ; every frame of it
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
hook_end:
        ASSERT hook_end <= NZ_BUF

; Chronos (Mastertronic 1987, 48K): every figure a hardware sprite over the scenery, from ready-made pictures.
; Engine nexclash/chronos.py, facts games/chronos.md; every game address is a SITE_* name (docs/sites/chronos.json).
; The game XORs each figure into its view buffer, copies the buffer to the screen and XORs the figures out again. Here the
; plotters only note (picture, place); at the copy the figures are XORed out first (the game's own routines), the copy runs at
; 28 MHz while the beam is below the view, the sprites change with it, and the figures are XORed back in, so that memory,
; registers and the game's own erase calls stay as the original's. The pass then waits out the time the fast copy saved.
; The game runs its loop with interrupts off. Entries are free bytes of the 48K ROM (alt ROM image); code and tables a page of
; RAM at slot 0 with its own stack; patterns at slot 1 while they are sent. Both are ROM again outside a hook.
        DEVICE ZXSPECTRUMNEXT
PG_HOOK EQU 26                                  ; not-address: 8K page of the hooks, at slot 0
PG_PAT  EQU 28                                  ; not-address: the patterns, 64 a page, at slot 1
ROM_ORG EQU 0x386E                              ; not-address: free bytes (0xFF) of the 48K ROM, alt ROM image
SETUP_ORG EQU 0xD000                            ; not-address: the loader stub's setup origin
SLOT1   EQU 0x2000                              ; not-address: where a page of slot 1 stands
PICS    EQU 61                                  ; not-address: pictures: ship 4, enemies 28, capsule 20, boss 9
MOSTFIG EQU 16                                  ; not-address: figures a pass
SLOTS   EQU 128                                 ; not-address: sprites and patterns of 4 bits
STRIP   EQU SITE_LOCAL_BUFFER + 121 * 32        ; the buffer lines 121-127 the ground strip is made from
BOSSPAD EQU 150                                 ; not-address: rounds of the wait
STRIPN  EQU 7 * 32                              ; not-address: their bytes
        INCLUDE "lib/hlib_speed.asm"

        ORG 0x0000                              ; not-address: slot 0
code:
HLIB_V_R EQU v_r
        INCLUDE "lib/hlib_r.asm"
page_on:

; =============================== entries, in the alt ROM image ===============================
        MACRO ENTER
        nextreg 0x50,PG_HOOK
        ld (v_sp),sp
        ld sp,HSTACK
        HLIB_R_IN
        ENDM
        MACRO LEAVE
        ld sp,(v_sp)
        HLIB_R_OUT
        nextreg 0x50,0xFF
        ENDM
        ORG ROM_ORG
t_new:    ENTER
          call h_new
          LEAVE
          jp SITE_LOCAL_LOOP_FIRST
t_blit:   ENTER
          call h_blit
          LEAVE
          srl b
          rr c
          jp SITE_LOCAL_BLIT_ON
t_erase:  ENTER
          call h_erase
          LEAVE
          ld bc,29                              ; not-address: the replaced instruction: the line step
          jp SITE_LOCAL_SHIP_ERASE_ON
t_ship:   ENTER
          call h_ship
          LEAVE
          ld b,8                                ; not-address: the replaced instructions: lines, sum
          ld c,0
          jp SITE_LOCAL_SHIP_DRAW_ON
t_boss:   ENTER
          call h_boss
          LEAVE
          jp c,SITE_LOCAL_BOSS_SHIFT
          jp SITE_LOCAL_BOSS_PLAIN
; the copy. The game's own plotters run from here, on the game's stack, with the ROM back at slot 0 (their hooks page in again).
t_copy:   ENTER
          call h_pre
          ld sp,(v_sp)
          pop hl                                ; the return: the plotters and the copier run at the stack depth they had
          ld (v_csp),sp
          nextreg 0x50,0xFF
t_out:    call SITE_LOCAL_DRAW_SHIP
          call SITE_LOCAL_DRAW_CAPSULE
          call SITE_LOCAL_DRAW_ENEMIES
          call SITE_LOCAL_DRAW_BOSS
          nextreg 0x50,PG_HOOK
          ld sp,HSTACK
          call h_mid
          ld sp,(v_csp)
          nextreg 0x50,0xFF
          call SITE_LOCAL_COPY_ROUTINE
          nextreg 0x50,PG_HOOK
          ld (v_csp),sp
          ld sp,HSTACK
          call h_post
          ld sp,(v_csp)
          nextreg 0x50,0xFF
t_in:     call SITE_LOCAL_DRAW_SHIP
          call SITE_LOCAL_DRAW_CAPSULE
          call SITE_LOCAL_DRAW_ENEMIES
          call SITE_LOCAL_DRAW_BOSS
          nextreg 0x50,PG_HOOK
          ld (v_csp),sp
          ld sp,HSTACK
          call h_end
          ld sp,(v_csp)
          HLIB_R_OUT
          nextreg 0x50,0xFF
          jp SITE_LOCAL_COPY_ON
t_attr:   ENTER
          call h_attr
          LEAVE
          jp SITE_LOCAL_ATTR_NEXT
t_zone:   ENTER
          call h_zone
          LEAVE
          ld sp,(SITE_LOCAL_VAR_STACK)
          jp SITE_LOCAL_EXIT_ZONE_ON
t_over:   ENTER
          call h_over
          LEAVE
          ld sp,(SITE_LOCAL_VAR_STACK)
          jp SITE_LOCAL_EXIT_OVER_ON
rom_end:

        ORG page_on
        MACRO R_SET delta                       ; keeps every register and flag
        push af
        ld a,(delta)
        call hlib_r_set
        pop af
        ENDM
        MACRO SAVE4
        push af
        push bc
        push de
        push hl
        ENDM
        MACRO LOAD4
        pop hl
        pop de
        pop bc
        pop af
        ENDM

; ---- a pass begins ----
h_new:  R_SET rd_new
        push af
        ld a,1
        ld (v_collect),a
        xor a
!neg_new:
        ld (v_n),a
        pop af
        ret

; ---- enemies and capsule: DE picture, BC position (bit 0: four dots right) ----
h_blit: HLIB_SPEED_IN v_speed
        R_SET rd_blit
        SAVE4
        ld a,c
        and 1
        add a,a
        add a,a
        ld (v_shift),a
        srl b
        rr c                                    ; BC = the buffer offset
        ld h,b
        ld l,c
        call place
        jr h_note
; ---- the ship: DE picture, HL buffer address ----
h_erase: HLIB_SPEED_IN v_speed
        R_SET rd_erase
        SAVE4
        jr h_buffer
h_ship: HLIB_SPEED_IN v_speed
        R_SET rd_ship
        SAVE4
h_buffer: xor a
        ld (v_shift),a
        ld bc,-SITE_LOCAL_BUFFER
        add hl,bc
        call place
h_note: call picture
        call c,add_fig
        LOAD4
        HLIB_SPEED_OUT v_speed
        ret
; ---- the boss: the same with the shift of its position word; carry is live ----
h_boss: HLIB_SPEED_IN v_speed
        SAVE4
        ld a,(rd_boss)
        jr c,.d
        dec a                                   ; the path not taken runs one jump more
.d:     call hlib_r_set
        ld a,(SITE_LOCAL_VAR_BOSSSHIFT)
        and 1
        add a,a
        add a,a
        ld (v_shift),a
        ld bc,-SITE_LOCAL_BUFFER
        add hl,bc
        call place
        jr h_note

; HL = buffer offset -> v_x = the sprite x of its first dot, v_y = the sprite y of its line. DE kept.
place:  ld a,l
        and 31                                  ; not-address: the column
        ld c,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,h                                  ; the line
        add a,32                                ; not-address: a sprite's y of line 0
        ld (v_y),a
        ld l,c
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(v_shift)
        add a,16                                ; not-address: column 4 stands at dot 16: 32 - 32 + 16
        ld c,a
        ld b,0
        add hl,bc
        ld (v_x),hl
        ret

; DE = picture address -> A = its number, carry set; carry clear: no picture of ours
picture: ld hl,-SITE_LOCAL_PICS_ENEMIES
        add hl,de                               ; carry: DE at or above the enemies
        jr nc,.low
        ld a,h
        cp high (28 * 32)
        jr c,.en
        jr nz,.ship
        ld a,l
        cp low (28 * 32)
        jr nc,.no
.en:    call div32
        add a,4                                 ; not-address: after the ship's
        scf
        ret
.ship:
.no:    and a
        ret
.low:   ld hl,-SITE_LOCAL_PICS_SHIP
        add hl,de
        jr nc,.cap
        call div32
        scf
        ret
.cap:   ld hl,-SITE_LOCAL_PICS_CAPSULE
        add hl,de
        jr nc,.boss
        ld a,h
        cp high (20 * 30)
        jr c,.c1
        jr nz,.boss
        ld a,l
        cp low (20 * 30)
        jr nc,.boss
.c1:    ld a,32                                 ; not-address: the capsule's first number
        ld bc,-30
.c2:    add hl,bc
        jr nc,.got
        inc a
        jr .c2
.got:   scf
        ret
.boss:  ld hl,boss
        ld b,9                                  ; not-address: boss pictures
        ld c,52                                 ; not-address: their first number
.b:     ld a,(hl)
        inc hl
        cp e
        jr nz,.bn
        ld a,(hl)
        cp d
        jr z,.bf
.bn:    inc hl
        inc c
        djnz .b
        and a
        ret
.bf:    ld a,c
        scf
        ret
div32:  ld a,l
        rlca
        rlca
        rlca
        and 7
        ld c,a
        ld a,h
        add a,a
        add a,a
        add a,a
        or c
        ret

; A = the picture: joins the list at v_x, v_y, while a pass collects
add_fig: ld c,a
        ld a,(v_collect)
        or a
        ret z
        ld a,(v_n)
        cp MOSTFIG
        ret nc
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,list
        add hl,de
        ld (hl),c
        inc hl
        ld de,(v_x)
        ld (hl),e
        inc hl
        ld (hl),d
        inc hl
        ld a,(v_y)
!neg_y:
        ld (hl),a
        ld hl,v_n
        inc (hl)
        ret

; ---- before the copy: speed, the strip with the figures in ----
h_pre:  HLIB_SPEED_IN v_speed2
        ld a,(v_r)
        ld (v_cr),a
        xor a
!neg_collect:
        ld (v_collect),a
        ld (v_ix),ix
        ld hl,STRIP
        ld de,strip_in
        ld bc,STRIPN
        ldir
        ret
; ---- the figures are out of the buffer: the strip clean kept, the one with the figures back; wait for the beam ----
h_mid:  ld hl,STRIP
        ld de,strip_out
        ld bc,STRIPN
        ldir
        ld hl,strip_in
        ld de,STRIP
        ld bc,STRIPN
!neg_strip:
        ldir
        HLIB_SPEED_OUT v_speed2
        ld bc,0x243B
        ld a,0x1F                               ; the video line's low byte
        out (c),a
        inc b
        ld de,0
        ld a,(v_sync)
        or a
        jr z,.go
.w:     in a,(c)                                ; 51 T a round, about two of the wait's at the end
        sub 124                                 ; not-address: from this line
        cp 112                                  ; not-address: to line 235
        jr c,.go
        inc de
        bit 3,d                                 ; no line counter: give up after 2048 rounds
        jr z,.w
.go:    ld (v_waited),de
        nextreg 0x07,3
        ret
; ---- the copy is done: E56F's registers kept, the sprites on show, the clean strip back ----
h_post: ld (v_ehl),hl
        ld (v_ede),de
        ld (v_ebc),bc
        push af
        pop hl
        ld (v_eaf),hl
        call show
        ld hl,strip_out
        ld de,STRIP
        ld bc,STRIPN
        ldir
        ret
; ---- the figures are back in: wait out the saved time, R, E56F's registers, IX ----
h_end:  HLIB_SPEED_OUT v_speed2
        ld hl,(padn)
        ld de,(v_waited)
        and a
        sbc hl,de
        jr c,.p0
        sbc hl,de
        jr c,.p0
        ld a,(SITE_LOCAL_VAR_BOSS)              ; a boss is drawn three times: more of the saved time is used up
        dec a
        jr nz,.nb
        ld de,BOSSPAD
        sbc hl,de
        jr c,.p0
.nb:    ld b,h
        ld c,l
        ld a,b
        or c
        jr z,.p0
!neg_pad:
.l:     dec bc
        ld a,b
        or c
        jr nz,.l
.p0:    ld a,(v_cr)
        ld (v_r),a
        ld a,(SITE_LOCAL_VAR_STRIP)             ; its branch is one instruction more
        or a
        ld a,(rd_copy)
        jr z,.r
        inc a
.r:     call hlib_r_set
        ld ix,(v_ix)
        ld hl,(v_eaf)
        push hl
        pop af
        ld hl,(v_ehl)
        ld de,(v_ede)
        ld bc,(v_ebc)
        ret

; ---- the colours of the view are written: a zone fade with ink = paper hides the figures, its end shows them again ----
h_attr: R_SET rd_attr
        SAVE4
        HLIB_SPEED_IN v_speed
        call blank
        ld hl,v_blank
        cp (hl)
!neg_attr:
        call nz,show
        HLIB_SPEED_OUT v_speed
        LOAD4
        ret
; A = 1: the view's ink is its paper
blank:  ld a,(SITE_LOCAL_SCREEN_COLOUR)
        ld c,a
        rrca
        rrca
        rrca
        xor c
        and 7
        ld a,0
        ret nz
        inc a
        ret
; ---- the loop is left: no sprite ----
h_zone: R_SET rd_zone
        jr h_off
h_over: R_SET rd_over
h_off:  SAVE4
        HLIB_SPEED_IN v_speed
        xor a
        ld (v_n),a
        ld (v_collect),a
!neg_exit:
        call show
        HLIB_SPEED_OUT v_speed
        LOAD4
        ret

; ---- the list -> sprites 0.., patterns sent to the slots that do not hold them; the rest of the last list off. IX kept ----
show:   push ix
        call blank
        ld (v_blank),a
        ld c,a
        xor a
        ld (v_k),a
        ld a,c
        or a
        jp nz,.off
        ld a,(v_n)
        or a
        jp z,.off
        ld (v_left),a
        ld hl,list
.f:     ld a,(hl)
        inc hl
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld (v_fx),de
        ld a,(hl)
        inc hl
        ld (v_fy),a
        ld (v_at),hl
        dec hl
        dec hl
        dec hl
        dec hl
        ld a,(hl)                               ; the picture
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl                               ; 8
        ld e,l
        ld d,h
        add hl,hl                               ; 16
        add hl,de                               ; 24 a picture
        ld de,pictab
        add hl,de
        push hl
        pop ix
        ld b,(ix+0)                             ; pieces
        ld l,(ix+2)
        ld h,(ix+3)
        ld (v_pat),hl
        ld a,(ix+1)                             ; the kind's sixteen
        ld (v_kind),a
.p:     ld a,(v_k)
        cp SLOTS
        jr nc,.off
        push bc
        call upload
        ld a,(v_k)
        nextreg 0x34,a
        ld a,(ix+4)                             ; dx, signed
        ld e,a
        add a,a
        sbc a,a
        ld d,a
        ld hl,(v_fx)
        add hl,de
        ld a,l
        nextreg 0x35,a
        ld a,(v_fy)
        add a,(ix+5)
        nextreg 0x36,a
        ld a,h
        and 1
        ld e,a
        ld a,(v_kind)
        or e
        nextreg 0x37,a
        ld a,(v_k)
        ld e,a
        srl a
        or 0xC0                                 ; on show, five bytes
!neg_on:
        nextreg 0x38,a
        ld a,e
        and 1
        rrca
        rrca
        or 0x80                                 ; four bits a dot, the half
        nextreg 0x39,a
        ld hl,v_k
        inc (hl)
        ld hl,(v_pat)
        inc hl
        ld (v_pat),hl
        inc ix
        inc ix
        pop bc
        djnz .p
        ld hl,(v_at)
        ld a,(v_left)
        dec a
        ld (v_left),a
        jp nz,.f
.off:   ld a,(v_k)
        ld c,a
        ld a,(v_was)
        sub c
        jr c,.done
        jr z,.done
        ld b,a
        ld a,c
!neg_off:
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        djnz .h
.done:  ld a,c
        ld (v_was),a
        pop ix
        ret

; slot v_k holds pattern v_pat
upload: ld a,(v_k)
        ld l,a
        ld h,0
        add hl,hl
        ld de,slotpat
        add hl,de
        ld de,(v_pat)
        ld a,(hl)
        cp e
        jr nz,.send
        inc hl
        ld a,(hl)
        cp d
        ret z
        dec hl
.send:  ld (hl),e
        inc hl
        ld (hl),d
        ld a,(v_k)
        rrca                                    ; the slot's number, its half in bit 7
        ld bc,0x303B
        out (c),a
        ld a,e                                  ; 64 patterns a page
        and 0xC0
        rlca
        rlca
        ld l,a
        ld a,d
        add a,a
        add a,a
        or l
        add a,PG_PAT
!neg_pat:
        nextreg 0x51,a
        ld a,e
        and 63                                  ; not-address: 64 a page
        ld h,a
        ld l,0
        srl h
        rr l
        ld a,h
        add a,high SLOT1
        ld h,a
        ld bc,0x805B                            ; not-address: 128 bytes, the pattern port
        otir
        nextreg 0x51,0xFF
        ret

; R's delta of each way out: O - E - N (mod 128)
rd_new:   db (1 - 9 - 4) & 127                  ; not-address: M1s
rd_blit:  db (4 - 9 - 8) & 127                  ; not-address: M1s
rd_erase: db (1 - 9 - 5) & 127                  ; not-address: M1s
rd_ship:  db (2 - 9 - 6) & 127                  ; not-address: M1s
rd_boss:  db (1 - 9 - 4) & 127                  ; not-address: M1s
rd_copy:  db 0                                  ; stored by the build (the copier's own instructions)
rd_attr:  db (1 - 9 - 4) & 127                  ; not-address: M1s
rd_zone:  db (2 - 9 - 6) & 127                  ; not-address: M1s
rd_over:  db (2 - 9 - 6) & 127                  ; not-address: M1s
v_sp:     dw 0
v_csp:    dw 0
v_r:      ds 3
v_cr:     db 0
v_speed:  db 0
v_speed2: db 0
v_collect: db 0
v_shift:  db 0
v_x:      dw 0
v_y:      db 0
v_n:      db 0
v_was:    db 0
v_k:      db 0
v_left:   db 0
v_blank:  db 0
v_kind:   db 0
v_at:     dw 0
v_fx:     dw 0
v_fy:     db 0
v_pat:    dw 0
v_ix:     dw 0
v_eaf:    dw 0
v_ebc:    dw 0
v_ede:    dw 0
v_ehl:    dw 0
v_waited: dw 0
v_sync:   db 1                                  ; 0: the copy starts at once
padn:     dw 0                                  ; stored by the build
boss:     ds 2 * 9                              ; stored by the build: the boss pictures' addresses
list:     ds 4 * MOSTFIG
pictab:   ds 24 * PICS                          ; stored by the build: pieces, sixteen, first pattern, places
slotpat:  ds 2 * SLOTS, 0xFF                    ; not-address: empty
strip_in: ds STRIPN
strip_out: ds STRIPN
          ds 64                                 ; not-address: the stack
HSTACK:
code_end:

; =============================== the start-up, called once by the loader stub ===============================
        ORG SETUP_ORG
setup:  nextreg 0x15,0x00
        nextreg 0x4B,0                          ; entry 0 of each sixteen: see-through
        nextreg 0x43,0x20
        nextreg 0x40,0
        ld hl,palette
        ld b,64                                 ; not-address: four sixteens
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x43,0x00
        xor a
.h:     nextreg 0x34,a
        nextreg 0x38,0
        inc a
        cp SLOTS
        jr nz,.h
        nextreg 0x1C,2
        nextreg 0x19,16                         ; not-address: the view's first dot
        nextreg 0x19,239                        ; not-address: its last
        nextreg 0x19,0                          ; not-address: its first line
        nextreg 0x19,120                        ; not-address: its last
        nextreg 0x15,0x01                       ; sprites on, the later one in front
        ret
palette: ds 64                                  ; stored by the build
setup_end:

        SAVEBIN "chro_rom.bin",ROM_ORG,rom_end-ROM_ORG
        SAVEBIN "chro_code.bin",code,code_end-code
        SAVEBIN "chro_setup.bin",SETUP_ORG,setup_end-SETUP_ORG

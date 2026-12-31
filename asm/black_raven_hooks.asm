; Black Raven (1997, TR-DOS disks, 128K): levels and saved games from the SD card, the figures as sprites.
; Engine nexclash/black_raven.py, facts games/black_raven.md, places docs/sites (SITE_LOCAL_* names).
;
;   save    a saved game goes to the card in one piece (73 sectors); the border turns white when the card refuses
;   again   a level the card does not give: a red border, and the game's own next try
;   first   the game's first instruction: the start-up's tail and registers go out of the ROM again (the game's random numbers read the whole ROM)
        DEVICE ZXSPECTRUMNEXT
SECTORS  EQU 73                 ; of a saved game
BORROWED EQU 0x3C97             ; not-address: the start-up's tail and registers stand in ROM 1's zeros from here on (nexclash/black_raven.py ROM_TAIL, ROM_REGS)

        ORG SITE_LOCAL_SAVE_WRITE
save:   pop de                  ; D = the slot's first track
        ld e,1
        ld b,SECTORS
        ld hl,SITE_LOCAL_SAVE_FIRST
        call SITE_LOCAL_DISK_STORE
        sbc a,a                 ; carry: refused
        out (HW_PORT_ULA),a
        jp SITE_LOCAL_SAVE_UNLOCK
save_end:

        ORG SITE_LOCAL_DISK_AGAIN
again:  ld a,2
        out (HW_PORT_ULA),a
        ds 4                    ; the original's room
again_end:

        ORG SITE_LOCAL_FREE_ROOM
first:  push af
        push hl
        push bc
        ld hl,SITE_IRQ_HANDLER
first_a: ld (hl),0xE5           ; the handler's first three bytes as they were; in the build with sprites its own way in
        inc hl
first_b: ld (hl),0xD5
        inc hl
first_c: ld (hl),0xC5
        ld hl,BORROWED
        ld b,105                ; not-address: all its zeros, to 0x3D00
        nextreg 0x8C,0xC0       ; the alternate ROM takes writes
.z:     ld (hl),0
        inc hl
        djnz .z
        nextreg 0x8C,0x80       ; and is read
        pop bc
        pop hl
        pop af
        jp SITE_IRQ_HANDLER
first_end:
        ASSERT first_end <= SITE_LOCAL_FREE_ROOM + 40

; ==== the figures as sprites =========================================================================================================
; Every figure passes SITE_LOCAL_PLOT_ENTRY. The hook notes it (place on the map, picture) and lets the game draw it into a spare page at 0xA000, so that the
; view buffer stays without figures and the draw keeps its time. When the buffer goes to the screen the list becomes 16 x 16 sprites of
; 4 bits (cut at fog, panel and boxes), shown at the next frame interrupt. In a scroll step the list stays, on the map, and gets what the new strip adds.
;   pages  P_CODE this code, the lists, two tables of sprites; P_TAB which picture is which, which pattern stands where; P_SPARE takes the draws
;   slots  the hooks stand in slot 5 (the only one the frame interrupt does not touch); slot 6 = the page of the units, slot 7 = P_TAB;
;          the interrupt's own hook gives slots 5-7 back as it found them
;   R      every hook leaves with R as the original has it there (the R_ numbers: what the hook's fetches differ, checked by the unit cases)
P_CODE  EQU 16                  ; not-address: Next pages (the engine: the same)
P_TAB   EQU 17                  ; not-address
P_SPARE EQU 18                  ; not-address
P_PIC   EQU 40                  ; not-address
P_VIEW  EQU 5                   ; not-address: the game's page at 0xA000
P_SCREEN EQU 14                 ; not-address: and at 0xC000 when its screen is paged in
MOST    EQU 125                 ; not-address: sprites and patterns for figures; sprite 127, patterns 125 to 127 are the arrow's
ENTRY   EQU 12                  ; not-address: bytes of a list entry: x, y (words, dots of the map), key, IX, cell (words), flags, 0
QUEUED  EQU 60                  ; not-address: patterns that can wait for the interrupt: those whose place is still on the screen
P_LATE  EQU 19                  ; not-address: Next page: 60 patterns cut for one place, then the queue: page and half, place's bit 0 = high up, high byte, pattern
QUEUE   EQU 0xDE00              ; not-address: slot 6 of eight
TOP     EQU 64                  ; not-address: lines: a sprite above it gets its pattern first, the others while the beam is on its way to them
ROWS    EQU 0xE000              ; not-address: P_TAB: 6 x 64 words, then the rows (nexclash/black_raven.py rows)
CELLS   EQU 0xF100              ; not-address: P_TAB: a cell's pattern + 1, or 0
COVER   EQU 0xF800              ; not-address: P_TAB: 32 bytes a row of 8 x 8 dots from -2, 28 rows: what no figure may cover
SPRITES EQU 0x303B              ; not-address: port: sprite and pattern number
PATTERN EQU 0x5B                ; not-address: port: pattern bytes

        INCLUDE "lib/hlib_speed.asm"

        MACRO NEW_R zvar, zadd  ; (zvar) = (zvar) + zadd in bits 0-6, bit 7 as it was. A = it; B, F lost
        ld a,(zvar)
        ld b,a
        add a,(zadd) & 0x7F
        xor b
        and 0x7F                ; not-address: R counts in 7 bits
        xor b
        ld (zvar),a
        ENDM
        MACRO ENTER zvar, zstk  ; a hook that keeps every register: zvar = its R, SP, A; zstk = its own stack
        push af
        ld a,r
        ld (zvar),a
        pop af
        ld (zvar + 1),sp
        ld sp,zstk
        push hl
        push de
        push bc
        push af
        ENDM
        MACRO LEAVE zvar, zadd, zway
        NEW_R zvar, zadd
        pop af
        ld (zvar + 3),a
        pop bc
        pop de
        pop hl
        ld sp,(zvar + 1)
        ld a,(zvar)
        ld r,a
        ld a,(zvar + 3)
        jp zway
        ENDM

; ---- in the game's own memory: the ways in and out ----------------------------------------------------------------------------------
        ORG SITE_LOCAL_FREE_ROOM + 40
ways:
w_isr:  push af                 ; the frame interrupt
        push bc
        push de
        push hl
        ld bc,HW_PORT_NEXT_REG_SELECT
        in e,(c)
        ld a,0x55
        out (c),a
        inc b
        in d,(c)
        nextreg 0x55,P_CODE
        jp isr_a
w_cont: call .go                ; the game's own
        nextreg 0x55,P_CODE
        jp isr_b
.go:    push hl
        push de
        push bc
        jp SITE_IRQ_HANDLER + 3
w_back: nextreg 0x55,0          ; written by isr_b
        ret
ways_end:
        ASSERT ways_end <= SITE_LOCAL_FREE_ROOM + 91

        ORG SITE_LOCAL_DEAD_PROMPT
ways2:
w_draw: ld (SITE_LOCAL_PLOT_SIZE),bc
        nextreg 0x55,P_CODE
        jp h_draw
w_spare: nextreg 0x55,P_SPARE
        jp SITE_LOCAL_PLOT_ENTRY + 4
w_drawn: nextreg 0x55,P_VIEW    ; the draw is back: the view buffer again
w_speed: nextreg 0x07,0         ; speed: inside the hook: the caller's speed, written by h_list
w_to:   jp 0                    ; written by h_draw
w_out:  nextreg 0x55,P_VIEW
w_goto: jp 0                    ; written by the hook that leaves here
w_list: nextreg 0x55,P_CODE
        jp h_list
w_copy: nextreg 0x55,P_CODE
        jp h_copy
w_side: call w_scr              ; the three beginnings of a scroll step's move
        exx
        ld b,0xFF
        jp SITE_LOCAL_MOVE_SIDE + 3
w_up:   call w_scr
        exx
        ld b,0x1A
        jp SITE_LOCAL_MOVE_UP + 3
w_down: call w_scr
        exx
        ld b,0xFD
        jp SITE_LOCAL_MOVE_DOWN + 3
w_scr:  nextreg 0x55,P_CODE
        jp h_scr
w_rest: nextreg 0x55,P_CODE
        jp h_rest
w_arr1: nextreg 0x55,P_SPARE
        jp SITE_LOCAL_ARROW_DRAW + 3
ways2_end:
        ASSERT ways2_end <= SITE_LOCAL_DEAD_PROMPT + 114

        ORG SITE_LOCAL_DEAD_DISK
ways3:
w_end:  nextreg 0x55,P_CODE
        jp h_end
w_box:  nextreg 0x55,P_CODE
        jp h_box
w_clear: nextreg 0x55,P_CODE
        jp h_clear
w_arrow: nextreg 0x55,P_CODE
        jp h_arrow
w_away: nextreg 0x55,P_CODE
        jp h_away
w_arr2: nextreg 0x56,P_SCREEN
w_view: nextreg 0x55,P_VIEW
        ret
ways3_end:
        ASSERT ways3_end <= SITE_LOCAL_DEAD_DISK + 50

; ---- P_CODE --------------------------------------------------------------------------------------------------------------------------
        ORG 0xA000              ; not-address: slot 5 of eight
code:
; the draw of a figure: BC lines and columns, DE its picture, (SP) who draws. HL and AF are free: the original loads them next
h_draw: ENTER v_r, h_top
        call speed_in
        ld hl,(v_sp)
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (v_ret),hl
        nextreg 0x56,P_VIEW     ; the units, at +0x2000
        nextreg 0x57,P_TAB
        ld a,l
        cp low SITE_LOCAL_RET_UNIT
        jr nz,.other
        ld a,h
        cp high SITE_LOCAL_RET_UNIT
        jr z,.unit
.other: ld a,l                  ; an effect or one of a fire's two; not the frames round the units: they stay in the scenery
        cp low SITE_LOCAL_RET_EFFECT
        jr z,.effect
        cp low SITE_LOCAL_RET_FIRE
        jr z,.effect
        cp low SITE_LOCAL_RET_BLAZE
        jp nz,h_pass
.effect: ld a,1
        jr .kind
.unit:  xor a
.kind:  ld (v_effect),a
        ld a,b
        ld (v_high),a
        call picture            ; -> HL its row
        jp nc,h_pass
        inc hl
        ld a,(hl)
        ld (n_flags),a
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (n_cell),hl
        ld a,(n_flags)
        and 3
        ld c,a
        ld b,0
        ld hl,t_count
        add hl,bc
        ld a,(hl)
        ld (n_count),a
        ld a,(SITE_LOCAL_PLOT_COLUMN) ; where it stands, in dots of the map
        ld l,a
        add a,a
        sbc a,a
        ld h,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,(SITE_LOCAL_PLOT_SHIFT)
        and 7
        or l
        ld l,a
        ld a,(SITE_LOCAL_CAMERA_X)
        call map
        ld (n_x),hl
        ld a,(v_high)
        ld b,a
        ld a,(SITE_LOCAL_PLOT_BOTTOM)
        sub b
        ld l,a
        ld h,0
        cp 0xE0                 ; not-address: a line above the view
        jr c,.down
        dec h
.down:  ld a,(SITE_LOCAL_CAMERA_Y)
        call map
        ld (n_y),hl
        ld a,(v_effect)
        or a
        jr nz,.fx
        ld (n_ix),ix
        ld a,(n_flags)          ; the order: the fallen first, then by the line they stand on
        and 0x38
        cp 3 * 8
        ld a,(v_high)
        ld c,a
        ld b,0
        add hl,bc
        jr nz,.key
        ld l,b
        ld h,b
.key:   ld (n_key),hl
        ld hl,v_skip            ; too many for the sprites: the farthest stay in the picture
        ld a,(hl)
        or a
        jr z,.room
        dec (hl)
        jp h_pass
.room:  call add_unit
        jp nc,h_pass
        jr .drawn
.fx:    call add_effect
        jp nc,h_pass
.drawn: ld hl,(v_ret)
        ld (w_to + 1),hl
        ld hl,(v_sp)            ; the draw comes back to w_drawn
        ld a,(v_faster)
        or a
        jr nz,.skip
        ld (hl),low w_drawn
        inc hl
        ld (hl),high w_drawn
        call slots_speed
        ld a,(v_cells)          ; more cells than the copy can make good: these draws at 28 MHz too
        cp MANY + 10
        jr c,.slow
        nextreg 0x07,3
.slow:  LEAVE v_r, R_DRAW, w_spare
.skip:  inc hl                  ; the option: not drawn at all
        inc hl
        ld (v_sp),hl
        ld hl,(v_ret)
        jr h_pass.to
h_pass: ld hl,SITE_LOCAL_PLOT_ENTRY + 4
.to:    ld (w_goto + 1),hl
        call slots_speed
        LEAVE v_r, R_PASS, w_out

speed_in: HLIB_SPEED_IN v_speed ; the game's speed noted, 28 MHz on. Every register kept
        ret

slots_speed: call game_slots
        ld a,(v_speed)
.neg_speed: nextreg 0x07,a
        ret

; HL + 16 x A
map:    ld e,a
        ld d,0
        ex de,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de
        ret

; the bank the game has at 0xC000, in slots 6 and 7 again. A lost
game_slots: ld a,(SITE_LOCAL_BANK_NOW)
        and 7
        add a,a
        nextreg 0x56,a
        inc a
        nextreg 0x57,a
        ret

; DE = a picture (the game's bank paged), IX = its unit -> carry, HL = its row in P_TAB; no carry: none of ours. BC, DE lost
picture: ld hl,SITE_LOCAL_MIRROR_ROOM
        or a
        sbc hl,de
        jr z,.mirror
        ld a,(SITE_LOCAL_BANK_NOW)
        and 7
        ld hl,t_banks
        add a,l
        ld l,a
        ld a,(hl)
        cp 0xFF
        ret z
.find:  srl a                   ; one of six indexes of 64 words: by the high byte of the address
        ld h,a
        ld a,0
        rra
        ld l,a
        ld a,d
        sub 0xC0                ; not-address: high byte of the bank's start
        jr c,.miss
        add a,a
        or l
        ld l,a
        ld a,h
        add a,high ROWS
        ld h,a
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        or h
        ret z
.row:   ld a,(hl)
        cp e
        jr z,.got
        inc hl
        bit 7,(hl)
        jr nz,.miss             ; the last of this high byte
        inc hl
        inc hl
        inc hl
        jr .row
.got:   scf
        ret
.miss:  or a
        ret
; a creature that looks left is turned round by the game in its own memory: the picture it came from, by the game's own sum
.mirror: push ix
        pop hl
        ld de,0x2000 + 2        ; not-address: slot 6 for slot 5; the unit's direction
        add hl,de
        ld a,8
        sub (hl)
        ld c,a                  ; 5, 6, 7 -> 3, 2, 1
        inc hl
        ld a,(hl)               ; its step
        inc hl
        ld e,(hl)               ; its type
        ld hl,SITE_LOCAL_CREATURE_WALK
        cp 0x80                 ; not-address: from here on it strikes
        jr c,.walk
        cp 0xA0                 ; not-address: or waits to
        ld a,0
        jr c,.walk
        ld hl,SITE_LOCAL_CREATURE_STRIKE
        ld a,c
        jr .sum
.walk:  and 1
        add a,c
        add a,c
.sum:   ex de,hl                ; DE = the table, L = the type
        ld h,0
        ld b,a
        ld a,l
        sub 9
        ld l,a
        add hl,hl
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld a,b                  ; x 96
        add a,a
        add a,b
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,de
        ex de,hl
        ld a,5
        jr .find

; the figure in n_x.. into the list of the units: at its place in the order when a strip is drawn, behind the others when the whole view is.
; -> carry: it is a sprite
add_unit: ld a,(v_strip)
        or a
        jr z,.last
        ld a,(v_units)          ; in the list already?
        or a
        jr z,.last
        ld b,a
        ld hl,units + 6
        ld de,ENTRY - 1
        ld ix,(n_ix)
.same:  ld a,(hl)
        inc hl
        cp ixl
        jr nz,.no
        ld a,(hl)
        cp ixh
        scf
        ret z
.no:    add hl,de
        djnz .same
        call room
        ret nc
        ld a,(v_units)          ; from the end: everyone in front of it one place on
        ld b,a
        ld hl,(v_uend)
.move:  push hl
        ld de,0 - ENTRY + 4
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)               ; the key of the one before
        ld hl,(n_key)
        or a
        sbc hl,de
        jr c,.on
        jr nz,.here
        pop hl                  ; the same line: by number
        push hl
        ld de,0 - ENTRY + 6
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        ld hl,(n_ix)
        or a
        sbc hl,de
        jr nc,.here
.on:    pop de
        push bc
        push de
        ld hl,0 - ENTRY
        add hl,de
        push hl
        ld bc,ENTRY
        ldir
        pop hl
        pop de
        pop bc
        djnz .move
        push hl
.here:  pop de
        jr .put
.last:  call room
        ret nc
        ld de,(v_uend)
.put:   ld hl,n_x
        ld bc,ENTRY
        ldir
        ld hl,(v_uend)
        ld bc,ENTRY
        add hl,bc
        ld (v_uend),hl
        ld hl,v_units
        inc (hl)
        scf
        ret

; n_count sprites more -> carry: there is room, and they are counted
room:   ld a,(n_count)
        ld hl,v_cells
        add a,(hl)
        cp MOST + 1
        ret nc
        ld (hl),a
        ret

add_effect: ld a,(v_strip)      ; a strip draws them all again: the first one empties their list
        dec a
        jr nz,.on
        ld a,2
        ld (v_strip),a
        call no_effects
.on:    call room
        ret nc
        ld de,(v_eend)
        ld hl,n_x
        ld bc,ENTRY
        ldir
        ld (v_eend),de
        ld hl,v_effects
        inc (hl)
        ld a,(n_count)
        ld hl,v_ecells
        add a,(hl)
        ld (hl),a
        scf
        ret
no_effects: ld hl,v_ecells
        ld a,(v_cells)
        sub (hl)
        ld (v_cells),a
        xor a
        ld (hl),a
        ld (v_effects),a
        ld hl,effects
        ld (v_eend),hl
        ret

; ---- a list of draws begins ----------------------------------------------------------------------------------------------------------
h_list: ENTER v_r, h_top
        call speed_in
        ld hl,(v_sp)
        ld a,(hl)
        cp low SITE_LOCAL_RET_WHOLE
        ld a,1
        jr nz,.strip
        xor a
.strip: ld (v_strip),a
        jr nz,.done
        ld (v_units),a
        ld (v_cells),a
        ld (v_ecells),a
        ld (v_boxes),a
        ld (v_skip),a
        ld hl,units
        ld (v_uend),hl
        call no_effects
        nextreg 0x56,P_VIEW     ; how many sprites this picture asks for
        call ask_effects
        ld (v_ask),hl
        ld de,0xFFFF
        call ask_units
        ld de,(v_ask)
        add hl,de
        ld de,MOST
        or a
        sbc hl,de
        jr c,.slots
        jr z,.slots
        ex de,hl                ; DE too many: so many of the farthest units
        call ask_units
        ld a,c
        ld (v_skip),a
.slots:
.done:  ld hl,SITE_LOCAL_LIST_BEGIN + 3
        ld (w_goto + 1),hl
        call slots_speed
        ld hl,SITE_LOCAL_DRAW_LINES   ; the instruction replaced
        ld (h_top - 2),hl
        LEAVE v_r, R_LIST, w_out

; effects and fires -> HL sprites
ask_effects: ld hl,0
        ld b,24                 ; not-address: a count
        ld de,SITE_LOCAL_EFFECTS + 4
.e:     ld a,(de)
        or a
        jr z,.n
        push hl
        ld hl,t_effects - 1
        add a,l
        ld l,a
        ld a,(hl)
        pop hl
        add a,l
        ld l,a
.n:     ld a,e
        add a,12                ; not-address: bytes of one
        ld e,a
        jr nc,.c
        inc d
.c:     djnz .e
        ld a,(SITE_LOCAL_FIRES)
        add a,a
        ld e,a
        ld d,0
        add hl,de
        ret

; the units in the order they will be drawn, until they are DE sprites -> HL sprites, C units
ask_units: ld (v_until),de
        ld hl,0
        ld c,l
        ld de,SITE_LOCAL_DRAW_LINES
.line:  ld a,(de)
        or a
        jr z,.next
        push de
        ld d,high SITE_LOCAL_DRAW_LINES + 1
.unit:  ld e,a
        push de                 ; the link, behind the unit's address and its place's
        push hl
        ld hl,0 - 4
        add hl,de
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld de,0x2000            ; not-address: slot 6 for slot 5
        add hl,de
        call ask_one
        pop hl
        ld e,a
        ld d,0
        add hl,de
        inc c
        ex de,hl
        ld hl,(v_until)
        or a
        sbc hl,de
        ex de,hl
        pop de
        jr z,.full
        jr c,.full
        ld a,(de)
        or a
        jr nz,.unit
        pop de
.next:  inc e
        ld a,e
        cp 0xD8                 ; not-address: lines a unit can stand on
        jr c,.line
        ret
.full:  pop de
        ret
; HL = a unit -> A = its sprites. HL, DE lost
ask_one: ld a,(hl)
        inc hl
        inc hl
        inc hl
        inc hl
        ld e,(hl)
        ld d,0
        or a
        ld a,e
        jr nz,.up
        cp 0x11                 ; not-address: the first type with a big one
        ld a,1
        ret c
        ld a,4
        ret
.up:    cp 9
        jr c,.t
        sub 9
.t:     ld e,a
        ld hl,SITE_LOCAL_CLASSES
        add hl,de
        ld e,(hl)
        ld hl,t_class
        add hl,de
        ld a,(hl)
        ret

; ---- the view goes to the screen -----------------------------------------------------------------------------------------------------
h_copy: ENTER v_r, h_top
        call speed_in
        ld hl,(v_sp)
        inc hl
        inc hl
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld de,SITE_LOCAL_RET_PASS
        or a
        sbc hl,de
        jr z,.show
        add hl,de
        ld de,SITE_LOCAL_RET_ORDERS   ; a message in the picture: h_box has cut it out
        or a
        sbc hl,de
        jr z,.done
        call gone               ; the map, the options: no figures
        jr .done
.show:  call commit
        ld a,1
        ld (a_on),a             ; it came with the buffer
        call ready
        ld a,(v_filled)         ; the time the figures took comes back: so many lines of the copy at 28 MHz (measured: a line gives 460 T back, the hooks
        ld b,a                  ; take 9,700 T a picture, 1,270 a cell, 610 a pattern)
        ld a,(v_cells)
        cp MANY                 ; more than it can give back
        jr nc,.most
        ld c,a
        add a,a
        add a,c
        add a,b
        add a,COPY_FAST
        cp 185                  ; not-address: lines
        jr c,.lines
.most:  ld a,184                ; not-address: the same
.lines: ld b,a
        ld a,192                ; not-address: the lines of the view
        sub b
        ld (v_rest),a
        ld a,b
        ld (h_top - 5),a        ; B
        ld hl,(v_sp)            ; the loop comes back to w_rest
        dec hl
        ld (hl),high w_rest
        dec hl
        ld (hl),low w_rest
        ld (v_sp),hl
        call game_slots
        jr .go
.done:  ld a,192                ; not-address: the lines of the view
        ld (h_top - 5),a        ; B
        call slots_speed
.go:    ld hl,SITE_LOCAL_COPY_LINE
        ld (w_goto + 1),hl
        ld hl,0xA000            ; not-address: the instructions replaced: HL the buffer, DE the screen in slot 6
        ld (h_top - 2),hl
        ld h,0xC0               ; not-address: the same
        ld (h_top - 4),hl
        LEAVE v_r, R_COPY, w_out

h_rest: ENTER v_r, h_top        ; the rest of the copy at the game's own speed
        ld a,(v_speed)
        nextreg 0x07,a
        ld a,(v_rest)
        ld (h_top - 5),a        ; B
        ld hl,SITE_LOCAL_COPY_LINE
        ld (w_goto + 1),hl
        LEAVE v_r, R_REST, w_out

; a scroll step: list and picture change in the same dark time. The new list first; then the wait for the end of the view; then the move at 28 MHz, while
; the frame interrupt, 56 lines later, shows the list
h_scr:  ENTER v_r, h_top
        call speed_in
        ld a,(v_speed)
        ld (v_later),a
        call commit
        ld a,1
        ld (v_hurry),a
        call ready
.wait:  ld a,0x1F               ; until the beam has left the view: line 192 and the 47 behind it
        call line
        sub 192                 ; not-address: a line
        cp 48                   ; not-address: lines
        jr nc,.wait
        ld a,0x1E
        call line
        rra
        jr c,.wait
        call game_slots
        ld hl,(v_sp)            ; back to the way that called: without its return address
        ld a,(hl)
        inc hl
        ld h,(hl)
        ld l,a
        ld (w_goto + 1),hl
        ld hl,(v_sp)
        inc hl
        inc hl
        ld (v_sp),hl
        LEAVE v_r, R_SCROLL, w_out
line:   ld bc,HW_PORT_NEXT_REG_SELECT
        out (c),a
        inc b
        in a,(c)
        ret
h_end:  ENTER v_r, h_top
        xor a
        ld (v_hurry),a
        ld a,(v_later)
        nextreg 0x07,a
        ld hl,SITE_LOCAL_MOVE_END + 3
        ld (w_goto + 1),hl
        ld hl,SITE_LOCAL_MOVE_MARK
        ld (h_top - 2),hl
        LEAVE v_r, R_END, w_out

; a box over the view: B wide, C high, D its line, E its column (in 8 dots)
h_box:  ENTER v_r, h_top
        call speed_in
        ld hl,v_boxes
        ld a,(hl)
        cp 8                    ; not-address: a count
        jr nc,.done
        inc (hl)
        add a,a
        add a,a
        ld hl,boxes
        add a,l
        ld l,a
        ld (hl),d
        inc l
        ld (hl),e
        call dark               ; the menu before the levels, with interrupts off: its boxes have a shadow, one field to the right and down
        jp pe,.level
        inc b
        inc c
.level: inc l
        ld (hl),b
        inc l
        ld (hl),c
        ld a,(v_on)
        or a
        jr z,.done
        call commit
        call ready
.done:  ld hl,SITE_LOCAL_BOX_DRAW + 3
        ld (w_goto + 1),hl
        call slots_speed
        ld de,(h_top - 2)       ; PUSH HL: on the game's stack
        ld hl,(v_sp)
        dec hl
        ld (hl),d
        dec hl
        ld (hl),e
        ld (v_sp),hl
        LEAVE v_r, R_BOX, .two
.two:   dec b
        dec b
        jp w_out

; the screen is cleared: no figures. DE = its end
h_clear: ENTER v_r, h_top
        call gone
        inc de
        ld (h_top - 2),de
        ld hl,SITE_LOCAL_SCREEN_CLEAR + 3
        ld (w_goto + 1),hl
        LEAVE v_r, R_CLEAR, w_out

; the arrow, drawn in the interrupt and out of it (never both at a time: SITE_LOCAL_ARROW_BUSY): BC = the place on the screen or in the buffer
h_arrow: ENTER a_r, a_top
        ld hl,(SITE_LOCAL_ARROW_AT)   ; the instruction replaced
        ld (a_top - 2),hl
        ld hl,(a_sp)            ; the draw comes back to w_arr2
        dec hl
        ld (hl),high w_arr2
        dec hl
        ld (hl),low w_arr2
        ld (a_sp),hl
        ld a,b
        cp 0xC0                 ; not-address: high byte of the screen
        jr c,.buffer
        ld a,1
        ld (a_on),a
        nextreg 0x56,P_SPARE
        LEAVE a_r, R_ARROW, SITE_LOCAL_ARROW_DRAW + 3
.buffer: LEAVE a_r, R_ARROW2, w_arr1
h_away: ENTER a_r, a_top
        xor a
        ld (a_on),a
        ld hl,(SITE_LOCAL_ARROW_KEPT) ; the instruction replaced
        ld (a_top - 2),hl
        ld hl,(a_sp)            ; the routine comes back to w_view
        dec hl
        ld (hl),high w_view
        dec hl
        ld (hl),low w_view
        ld (a_sp),hl
        LEAVE a_r, R_AWAY, SITE_LOCAL_ARROW_AWAY + 3

; ---- the list becomes sprites --------------------------------------------------------------------------------------------------------
; -> a table that waits in v_new; the caller says when (v_ready). IX kept
commit: push ix
        nextreg 0x57,P_TAB
        xor a
        ld (v_ready),a
        ld (v_off),a
        ld (v_queued),a
        ld (v_filled),a
        ld (v_full),a
        inc a
        ld (v_on),a
        call ground
        call cover
        ld a,(v_show)
        xor 1
        ld (v_new),a
        inc a                   ; bit 0 or 1: the patterns this table uses
        ld (v_bit),a
        cpl
        ld c,a
        ld hl,uses
        ld b,MOST
.free:  ld a,(hl)
        and c
        ld (hl),a
        inc hl
        djnz .free
        ld hl,table0
        ld a,(v_new)
        or a
        jr z,.t0
        ld hl,table1
.t0:    ld (v_out),hl
        xor a
        ld (v_made),a
        ld a,(v_units)
        ld ix,units
        call figures
        ld a,(v_effects)
        ld ix,effects
        call figures
        ld a,(v_made)
        ld hl,v_count0
        ld de,(v_new)
        ld d,0
        add hl,de
        ld (hl),a
        pop ix
        ret

figures: or a
        ret z
        ld b,a
.f:     push bc
        ld a,(ix + 10)
        and 0x38
        add a,a
        ld (v_colour),a
        ld a,(ix + 10)          ; its cells: 1, 2 x 2, 1 x 2
        and 3
        ld hl,t_first
        add a,l
        ld l,a
        ld l,(hl)
        ld h,high t_shapes
        ld e,(ix + 8)
        ld d,(ix + 9)
.c:     ld (v_cell),de
        push hl
        ld e,(ix + 0)
        ld d,(ix + 1)
        ld c,(hl)
        ld a,(SITE_LOCAL_CAMERA_X)
        call place
        jr nc,.out
        ld (v_x),hl
        ld e,(ix + 2)
        ld d,(ix + 3)
        pop hl
        push hl
        inc hl
        ld c,(hl)
        ld a,(SITE_LOCAL_CAMERA_Y)
        call place
        jr nc,.out
        ld (v_y),hl
        call sprite
.out:   pop hl
        inc hl
        inc hl
        ld de,(v_cell)
        inc de
        ld a,(hl)
        inc a
        jr nz,.c
        ld bc,ENTRY
        add ix,bc
        pop bc
        djnz .f
        ret

; DE = a place on the map, A = the camera there, C = the cell's place in the picture -> HL on the screen; carry: in the view, wholly or partly
place:  ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ex de,hl
        ld b,0
        add hl,bc
        or a
        sbc hl,de
        ld a,h
        inc a
        jr z,.left
        dec a
        or a                    ; no carry
        ret nz                  ; far out
        ld a,l
        cp 192                  ; not-address: dots of the view
        ret
.left:  ld a,0xF0               ; not-address: 16 dots out
        cp l
        ret

; one cell at v_x, v_y
sprite: call covered            ; the fields of 8 x 8 it touches: carry: all covered; Z: none
        ret c
        jr nz,.cut
        ld hl,(v_cell)
        ld de,CELLS
        add hl,de
        ld a,(hl)
        or a
        jr nz,.have
        push hl
        call slot               ; -> v_slot, a pattern to fill; v_old: its picture is still on the screen
        call free_owner
        ld de,(v_cell)
        ld (hl),d
        dec hl
        ld (hl),e
        pop hl
        ld a,(v_slot)
        inc a
        ld (hl),a
        call source
        ld a,(v_old)
        or a
        jr z,.now
        ld a,(v_queued)
        cp QUEUED
        jr nc,.now
        call wait
        jr .set
.cut:   call slot               ; a pattern of its own for this place
        call free_owner
        ld (hl),0xFF
        dec hl
        ld (hl),0xFF
        call cut
        ld hl,buffer
        ld a,(v_old)
        or a
        jr z,.now
        ld a,(v_queued)
        cp QUEUED
        jr nc,.now
        nextreg 0x56,P_LATE     ; kept in a place of its own until then
        ld d,a
        ld e,0
        srl d
        rr e
        ld a,d
        or 0xC0                 ; not-address: slot 6
        ld d,a
        push de
        ld bc,128               ; not-address: bytes of a pattern
        ldir
        pop hl
        ld d,P_LATE
        call wait
        jr .set
.now:   ld a,(v_slot)
        call fill
        ld hl,v_filled
        inc (hl)
        jr .set
.have:  dec a
        ld (v_slot),a
.set:   ld a,(v_slot)
        ld c,a
        ld hl,uses
        add a,l
        ld l,a
        ld a,(v_bit)
        or (hl)
        ld (hl),a
        ld hl,(v_x)             ; its line in the table: x, y, colours, the fifth byte, the fourth (which shows it and goes on to the next)
        ld de,32                ; not-address: a sprite's place counts from 32 dots outside
        add hl,de
        ex de,hl
        ld hl,(v_out)
        ld (hl),e
        inc hl
        ld a,(v_y)
        add a,32                ; not-address: the same
        ld (hl),a
        inc hl
        ld a,(v_colour)
        or d
        ld (hl),a
        inc hl
        ld a,c
        rrca
        rrca
        and 0x40
        or 0x80                 ; not-address: 4 bits a dot
        ld (hl),a
        inc hl
        ld a,c
        srl a
        or 0xC0                 ; not-address: shown, five bytes
        ld (hl),a
        inc hl
        ld (v_out),hl
        ld hl,v_made
        inc (hl)
        ret

; the cell that had pattern v_slot has none now -> HL = the high byte of its entry in `owners`
free_owner: ld a,(v_slot)
        ld l,a
        ld h,0
        add hl,hl
        ld de,owners
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc d
        ret z                   ; none
        dec d
        push hl
        ld hl,CELLS
        add hl,de
        ld (hl),0
        pop hl
        ret

; -> v_slot = a pattern that is on neither table, v_old = 0; or one that only the table on the screen uses, v_old = 1
slot:   ld a,(v_full)
        ld (v_old),a
        ld hl,(v_slot_next)     ; `uses` begins a page
        or a
        jr nz,.old
        ld a,MOST
        sub l
        ld c,a
        xor a
        ld b,a
        cpir
        jr z,.got
        ld l,a
        ld c,MOST
        cpir
        jr z,.got
        inc a                   ; none is free: not looked for again in this picture
        ld (v_full),a
        jr slot
.got:   dec l
        jr .is
.old:   ld a,(v_bit)
        ld c,a
        ld b,MOST
.l:     inc l
        ld a,l
        cp MOST
        jr c,.in
        ld l,0
.in:    ld a,(hl)
        and c
        jr z,.is
        djnz .l
.is:    ld a,l
        ld (v_slot),a
        ld (v_slot_next),a
        ret

; v_cell -> HL = its 128 bytes, its page in slot 6; D = the page
source: ld hl,(v_cell)
        ld a,l
        and 63                  ; not-address: cells of a page, less one
        add hl,hl
        add hl,hl
        ld c,a
        ld a,h
        add a,P_PIC
        nextreg 0x56,a
        ld d,a
        ld a,c
        rrca
        ld l,a
        and 0x1F
        or 0xC0                 ; not-address: slot 6
        ld h,a
        ld a,l
        and 0x80
        ld l,a
        ret

port:   srl a                   ; the port takes the number in bits 0-5 and its half in bit 7
        jr nc,.p
        or 0x80
.p:     ld bc,SPRITES
        out (c),a
        ret

; pattern v_slot waits for the blank: from page D, HL
wait:   nextreg 0x56,P_LATE
        push hl
        ld hl,v_queued
        ld a,(hl)
        inc (hl)
        add a,a
        add a,a
        ld h,high QUEUE
        ld l,a
        pop bc
        ld (hl),d
        inc l
        ld a,(v_y)
        add a,16                ; not-address: a sprite can begin so many lines above the view
        cp TOP + 16
        ld a,c
        adc a,0
        ld (hl),a
        inc l
        ld (hl),b
        inc l
        ld a,(v_slot)
        ld (hl),a
        ret

; ---- what no figure may cover: fog, the panel, boxes ---------------------------------------------------------------------------------
cover:  ld hl,COVER
        ld de,COVER + 1
        ld (hl),0
        ld bc,28 * 32 - 1       ; not-address: a table
        ldir
        ld hl,COVER + 26        ; the panel begins at 24 fields
        ld de,32
        ld b,28                 ; not-address: rows
.p:     ld (hl),1
        inc l
        ld (hl),1
        dec l
        add hl,de
        djnz .p
.fog:   ld a,(SITE_LOCAL_CAMERA_Y)    ; the map: 64 bytes a row, bit 7 = fog
        ld l,a
        ld h,0
        ld b,6
.x:     add hl,hl
        djnz .x
        ld a,(SITE_LOCAL_CAMERA_X)
        add a,l
        ld l,a
        ld de,SITE_LOCAL_MAP
        add hl,de
        ex de,hl
        ld hl,COVER + 2 * 32 + 2
        ld c,12                 ; not-address: tiles of the view
.row:   ld b,12                 ; not-address: the same
.tile:  ld a,(de)
        inc de
        rla
        jr nc,.clear
        ld (hl),1
        inc l
        ld (hl),1
        set 5,l                 ; the row below: rows begin at a multiple of 64 bytes here
        ld (hl),1
        dec l
        ld (hl),1
        res 5,l
.clear: inc l
        inc l
        djnz .tile
        push de
        ld de,64 - 24           ; not-address: to the next row
        add hl,de
        pop de
        ld a,e
        add a,64 - 12           ; not-address: the same on the map
        ld e,a
        jr nc,.r
        inc d
.r:     dec c
        jr nz,.row
        ld a,(v_boxes)
        or a
        ret z
        ld b,a
        ld hl,boxes
.box:   push bc
        ld e,(hl)               ; its line
        inc hl
        ld a,(hl)               ; its column
        inc hl
        ld b,(hl)
        inc hl
        ld c,(hl)
        inc hl
        push hl
        ld l,e
        inc l
        inc l
        ld h,0
        ld d,5
.b:     add hl,hl
        dec d
        jr nz,.b
        add a,2
        ld e,a
        ld d,high COVER
        add hl,de
.line:  push bc
        push hl
.f:     ld a,l
        and 31                  ; not-address: fields of a row, less one
        cp 26                   ; not-address: the panel
        jr nc,.end
        ld (hl),1
        inc hl
        djnz .f
.end:   pop hl
        pop bc
        ld de,32
        add hl,de
        ld a,h
        cp high COVER + 3
        jr c,.more
        ld a,l
        cp 0x40                 ; not-address: behind the last line of the screen
        jr nc,.nomore
.more:  dec c
        jr nz,.line
.nomore: pop hl
        pop bc
        djnz .box
        ret

; -> (v_masks) three rows of bits: the fields a cell at v_x, v_y touches that are covered; Z: none; carry: all of those it touches
covered: ld hl,(v_y)
        ld a,l
        and 7
        ld (v_ybit),a
        ld a,2
        jr z,.r2
        inc a
.r2:    ld (v_rows),a
        ld de,16                ; not-address: two fields
        add hl,de
        ld a,l
        and 0xF8
        ld l,a
        add hl,hl
        add hl,hl
        ld de,(v_x)
        ld a,e
        and 7
        ld (v_xbit),a
        ld a,2
        jr z,.c2
        inc a
.c2:    ld (v_columns),a
        ld a,e
        sra d
        rra
        sra d
        rra
        sra d
        rra
        add a,2
        ld e,a
        ld d,high COVER
        add hl,de
        push ix
        ld ix,v_masks
        ld a,(v_rows)
        ld b,a
        ld de,0                 ; D: any covered, E: any free
.row:   push bc
        push hl
        ld a,(v_columns)
        ld b,a
        ld c,0
.f:     ld a,(hl)
        inc hl
        or a
        jr z,.free
.neg_cover: inc d
        jr .n
.free:  inc e
.n:     rra
        rl c
        djnz .f
        ld a,(v_columns)
        cp 3
        jr z,.three
        sla c
.three: ld (ix + 0),c
        inc ix
        pop hl
        ld bc,32
        add hl,bc
        pop bc
        djnz .row
        pop ix
        ld a,e
        or a
        scf
        ret z                   ; nothing of it is free
        ld a,d
        or a                    ; no carry
        ret

; v_cell's picture without the covered fields -> buffer
cut:    call source
        ld de,buffer
        ld bc,128               ; not-address: bytes of a pattern
        ldir
        ld hl,buffer
        ld b,16                 ; not-address: lines
        ld a,(v_ybit)
        ld c,a
.line:  push bc
        push hl
        ld a,c                  ; which row of fields
        rrca
        rrca
        rrca
        and 3
        ld hl,v_masks
        add a,l
        ld l,a
        ld a,(hl)               ; bits 2-0: its three fields, covered
        ld de,0                 ; 24 dots in D, E, C, set = covered
        ld c,e
        bit 2,a
        jr z,.a
        dec d
.a:     bit 1,a
        jr z,.b
        dec e
.b:     bit 0,a
        jr z,.c
        dec c
.c:     ld a,(v_xbit)
        or a
        jr z,.at
        ld b,a
.s:     sla c
        rl e
        rl d
        djnz .s
.at:    pop hl
        ld c,2
.half:  ld b,4                  ; not-address: bytes, two dots each
.dots:  xor a
        rl d
        jr c,.d1
        or 0xF0                 ; not-address: a dot
.d1:    rl d
        jr c,.d2
        or 0x0F                 ; not-address: a dot
.d2:    and (hl)
        ld (hl),a
        inc hl
        djnz .dots
        ld d,e
        dec c
        jr nz,.half
        pop bc
        inc c
        djnz .line
        ret

; the ring round the figures has the colour of the field, which the level brings
; (read from a cell of the view that no box covers: the menu's battle is yellow whatever level the game has noted)
ground: nextreg 0x57,P_SCREEN
        ld a,(0xFA65)           ; not-address: slot 7: row 19, column 5 of the screen's cells
        nextreg 0x57,P_TAB
        rrca
        rrca
        rrca
        and 7
        ld hl,v_ground
        cp (hl)
.neg_ring: ret z
        ld (hl),a
        ld hl,t_paper
        add a,l
        ld l,a
        ld l,(hl)
        nextreg 0x43,0x20       ; the sprites' first palette
        ld a,(v_painted)        ; bits 0-4: kinds whose ring has a colour of its own
        ld d,a
        ld a,3
        ld b,5
.k:     rr d
        jr c,.own
        nextreg 0x40,a
        ld c,a
        ld a,l
        nextreg 0x41,a
        ld a,c
.own:   add a,16                ; not-address: colours of a kind
        djnz .k
        nextreg 0x43,0
        ret

; ---- the frame interrupt -------------------------------------------------------------------------------------------------------------
isr_a:  ld a,r                  ; D = the page at slot 5, E = the register selected, BC = the data port
        ld (i_r),a
        ld (i_now),a
        ld (i_select),de
        ld l,0x07
        call .read
        ld a,h
        and 3
        ld (i_speed),a
        nextreg 0x07,3
        ld l,0x56
        call .read
        ld d,h
        ld l,0x57
        call .read
        ld e,h
        ld (i_slots),de
        ld a,(v_off)
        or a
        call nz,none
        ld a,(v_ready)
        or a
        call nz,show
        ld de,(i_slots)
        ld a,d
        nextreg 0x56,a
        ld a,e
        nextreg 0x57,a
        ld a,(v_hurry)
        or a
        jr nz,.fast
        ld a,(i_speed)
        nextreg 0x07,a
.fast:  NEW_R i_now, R_IN
        ld r,a
        pop hl
        pop de
        pop bc
        pop af
        jp w_cont
.read:  dec b
        out (c),l
        inc b
        in h,(c)
        ret

isr_b:  push af
        push bc
        push de
        push hl
        ld a,r
        ld (i_now),a
        nextreg 0x07,3
        call arrow
        ld a,(i_select + 1)
        ld (w_back + 3),a
        cp P_CODE
        jr nz,.game
        ld de,(i_slots)         ; it came into a hook: the hook's pages again
        ld a,d
        nextreg 0x56,a
        ld a,e
        nextreg 0x57,a
.game:                          ; into the game: the bank stays that the game's own interrupt paged last: what the interrupt found can be one behind (it came
                                ; between the game's note of a bank and its OUT)
        ld bc,HW_PORT_NEXT_REG_SELECT
        ld a,(i_select)
        out (c),a
        ld hl,i_r               ; what the original's interrupt adds to R also goes to a hook it came in, which gives R back at its end
        ld a,(i_now)
        sub (hl)
        add a,R_WHOLE & 0x7F
        ld c,a
        ld hl,v_r
        ld a,(hl)
        ld b,a
        add a,c
        xor b
        and 0x7F                ; not-address: R counts in 7 bits
        xor b
        ld (hl),a
        NEW_R i_now, R_OUT
        ld a,(i_speed)
        nextreg 0x07,a
        pop hl
        pop de
        pop bc
        ld a,(i_now)
        ld r,a
        pop af
        jp w_back

; the frame interrupt shows the new table, or takes all away; where the game has interrupts off (the menu before the levels) it is done at once
; P/V = the game has interrupts on; the second read only where the first said off (an interrupt can come inside it)
dark:   ld a,i
        ret pe
        ld a,i
        ret
ready:  ld a,1
        ld (v_ready),a
        call dark
        ret pe
        jr show
gone:   ld a,1
        ld (v_off),a
        call dark
        ret pe
none:   xor a                   ; no figures from here on
        ld (v_off),a
        ld (v_ready),a
        ld (v_on),a
        ld c,a
        jr hide_sprites
show:   ld a,(v_new)
        ld (v_show),a
        or a
        ld hl,table0
        ld a,(v_count0)
        jr z,.t
        ld hl,table1
        ld a,(v_count0 + 1)
.t:     ld c,a
        nextreg 0x34,0          ; the number of the sprite; register 0x78 goes on to the next
        or a
        jr z,.shown
        ld b,a
.s:     ld a,(hl)
        inc hl
        nextreg 0x35,a
        ld a,(hl)
        inc hl
        nextreg 0x36,a
        ld a,(hl)
        inc hl
        nextreg 0x37,a
        ld a,(hl)
        inc hl
        nextreg 0x39,a
        ld a,(hl)
        inc hl
        nextreg 0x78,a
        djnz .s
.shown: call hide_sprites
        ld a,(v_queued)
        or a
        jr z,.none
        nextreg 0x57,P_LATE
        ld c,1                  ; first those high up, then the others
.pass:  ld a,(v_queued)
        ld b,a
        ld hl,QUEUE + 0x2000    ; not-address: slot 7
.q:     ld d,(hl)
        inc l
        ld e,(hl)
        inc l
        ld a,e
        xor c
        rra
        jr c,.other
        push bc
        ld a,d
        nextreg 0x56,a
        ld d,(hl)
        inc l
        ld a,(hl)
        push hl
        ex de,hl
        res 0,l
        call fill
        pop hl
        pop bc
        jr .next
.other: inc l
.next:  inc l
        djnz .q
        dec c
        jr z,.pass
        xor a
        ld (v_queued),a
.none:  xor a
        ld (v_ready),a
        ret
hide_sprites:   ld a,(v_shown)          ; C = the sprites that stay; those behind them go
        sub c
        ld b,a
        ld a,c
        ld (v_shown),a
        ret c
        ret z
        nextreg 0x34,a
.h:     nextreg 0x78,0
        djnz .h
        ret

code_end:

; ---- numbers and tables: from here on not in the .nex's code block but written by the engine (t_) or zero
        ALIGN 256
t_shapes:                       ; places of the cells in a picture, as the start-up cuts them
.one:   db 0,0,0xFF
.four:  db 0,0, 8,0, 0,8, 8,8, 0xFF
.high:  db 0,0, 0,8, 0xFF
.large: db 0,0, 16,0, 0,16, 16,16, 0xFF
t_first: db low t_shapes.one, low t_shapes.four, low t_shapes.high, low t_shapes.large
t_count: db 1,4,2,4
t_class: db 1,4,2               ; SITE_LOCAL_CLASSES: 0 16 x 16, 1 24 x 24, 2 16 x 24
t_banks: db 0,1,0xFF,2,3,0xFF,4,0xFF       ; the bank's index in ROWS
t_effects: ds 24                ; an effect's sprites, by its number less one: written by the engine
t_paper: db 0x00,0x03,0xE0,0xE3,0x1C,0x1F,0xFC,0xFF        ; not-address: the bright colours as RRRGGGBB
v_masks: ds 3
v_filled: db 0                  ; patterns this picture has filled
v_painted: db 0
v_rest: db 0                    ; lines of the view still to copy
boxes:  ds 32
        ALIGN 128
buffer: ds 128
        ALIGN 256
uses:   ds 128
        ds 128                  ; the hooks' own stack
h_top:
v_r:    db 0
v_sp:   dw 0
        db 0
v_speed: db 0
v_later: db 0
v_ret:  dw 0
v_faster: db 0
v_effect: db 0
v_high: db 0
n_x:    dw 0
n_y:    dw 0
n_key:  dw 0
n_ix:   dw 0
n_cell: dw 0
n_flags: db 0
        db 0
n_count: db 0
v_strip: db 0
v_units: db 0
v_uend: dw 0
v_effects: db 0
v_eend: dw 0
v_cells: db 0
v_ecells: db 0
v_skip: db 0
v_ask:  dw 0
v_until: dw 0
v_boxes: db 0
v_off:  db 0
v_on:   db 0
v_ready: db 0
v_hurry: db 0
v_show: db 0
v_new:  db 0
v_bit:  db 0
v_count0: db 0,0
v_shown: db 0
v_made: db 0
v_queued: db 0
v_out:  dw 0
v_colour: db 0
v_cell: dw 0
v_x:    dw 0
v_y:    dw 0
v_slot: db 0
v_slot_next: dw uses
v_full: db 0
v_old:  db 0
v_ground: db 0
v_xbit: db 0
v_ybit: db 0
v_rows: db 0
v_columns: db 0
i_r:    db 0
i_now:  db 0
i_select: dw 0
i_slots: dw 0
i_speed: db 0
        ds 24                   ; the arrow's stack
a_top:
a_r:    db 0
a_sp:   dw 0
        db 0
a_on:   db 0
; code again, in the room that is left here: the arrow's sprite, from the frame interrupt
arrow:  nextreg 0x34,127        ; not-address: the last sprite: on top
        ld a,(a_on)
        or a
        jr nz,.on
        nextreg 0x38,0
        ret
.on:    ld hl,(SITE_LOCAL_ARROW_AT)
        ld a,l
        add a,32                ; not-address: a sprite's place counts from 32 dots outside
        nextreg 0x35,a
        ld a,0
        adc a,0x50              ; not-address: the sixth sixteen colours
        nextreg 0x37,a
        ld a,h
        add a,32                ; not-address: the same
        nextreg 0x36,a
        ld a,(SITE_LOCAL_ARROW_PICTURE)
        sub low SITE_LOCAL_ARROW_FIRST ; three pictures of 16 bytes, one behind the other
        rrca
        rrca
        rrca
        rrca
        add a,MOST
        ld l,a
        rrca
        rrca
        and 0x40                ; not-address: the pattern's half
        or 0x80                 ; not-address: 4 bits a dot
        nextreg 0x39,a
        ld a,l
        srl a
        or 0xC0                 ; not-address: shown, five bytes
        nextreg 0x38,a
        ret
; 128 bytes at HL into pattern A. A kept
fill:   push af
        call port
        ld c,PATTERN
        ld a,4                  ; not-address: times 32 bytes: one after the other, a fifth faster than OTIR
.f:     DUP 32
        outi
        EDUP
        dec a
        jr nz,.f
        pop af
        ret
        ALIGN 256
owners: ds 2 * MOST, 0xFF
table0: ds 5 * MOST
table1: ds 5 * MOST
units:  ds 102 * ENTRY
effects: ds 72 * ENTRY
data_end:
        ASSERT data_end <= 0xC000       ; not-address: slot 5's end

; what a hook's own fetches and those it stands for differ: found and held by the unit cases
R_DRAW  EQU 111
R_PASS  EQU 116
R_LIST  EQU 117
R_COPY  EQU 119
R_REST  EQU 116
COPY_FAST EQU 36                ; not-address: lines: 21 for the picture itself, 15 for the nine interrupts of a pass (800 T each) and the machine's waits
MANY    EQU 50                  ; not-address: cells
R_SCROLL EQU 114
R_END   EQU 117
R_BOX   EQU 116
R_CLEAR EQU 119
R_ARROW EQU 115
R_ARROW2 EQU 112
R_AWAY  EQU 117
R_IN    EQU 102
R_OUT   EQU 114
R_WHOLE EQU 24

; ---- once, at the start: the colours, the arrow's patterns, no sprite shown (the engine puts `colours` in) -------------------------------
        ORG 0xD000              ; not-address: behind the loader's stub (sdsave.SETUP_ORG)
setup:  call make
        nextreg 0x15,0x01       ; sprites on top, not over the border
        nextreg 0x1C,0x02       ; the clip window of the sprites: the whole paper
        nextreg 0x19,0
        nextreg 0x19,255
        nextreg 0x19,0
        nextreg 0x19,191
        nextreg 0x4B,0          ; colour 0 of a pattern is clear
        nextreg 0x43,0x20       ; the sprites' first palette
        nextreg 0x40,0
        ld hl,colours
        ld b,96                 ; not-address: six kinds of 16
.c:     ld a,(hl)
        inc hl
        nextreg 0x41,a
        djnz .c
        nextreg 0x43,0
        nextreg 0x55,P_PIC      ; the arrow's three pictures are the first three
        ld hl,0xA000            ; not-address: slot 5 of eight
        ld bc,SPRITES
        ld a,0x80 + 62          ; not-address: pattern 125 (126 and 127 behind it)
        out (c),a
        ld bc,0x8000 + PATTERN  ; not-address: B = 128 bytes, then 256
        otir
        otir
        nextreg 0x55,P_VIEW
        nextreg 0x34,0
        ld b,128                ; not-address: all of them
.h:     nextreg 0x78,0
        djnz .h
        ret
colours: ds 96

; the game's pictures become patterns, eight dots at a time: a column of ink bytes and mask bytes by turns (ink = line; both = clear; mask alone
; turns a dot over). Clear dots that touch the outside, or the edge of the picture, are the ring; the other clear ones the fill. 1.2 seconds at 28 MHz
OUTS    EQU 0xE0                ; not-address: high bytes of pages in the loader's own bank, a column of dots each: OUTS + 1..4 the ink's clear bits, with a
                                ; rim of set bits round them (OUTS and + 5, and line 0 and the one behind the last)
MASKS   EQU 0xE8                ; not-address: + 1..4 the mask
LOW1    EQU 0xF0                ; not-address: + 0..3 bit 0 of a dot's colour
HIGH1   EQU 0xF4                ; not-address: + 0..3 bit 1
TURNED  EQU 0xE7                ; not-address: a byte's bits the other way round
FOUR    EQU 0xE6                ; not-address: four dots, bits 1 and bits 0 -> the first two as a pattern byte; the last two: behind a shift
make:   nextreg 0x07,3
        nextreg 0x69,0x40       ; not-address: the second screen, the game's own, while the pictures are made: the first one's memory holds the game
        ld hl,TURNED * 256
.rev:   ld a,l
        ld b,8
.r:     rrca
        rl (hl)
        djnz .r
        inc l
        jr nz,.rev
        ld hl,FOUR * 256        ; index: bit 1 of dots a, b in bits 3, 2; bit 0 of them in bits 1, 0
.f:     xor a
        bit 3,l
        jr z,.f1
        or 0x20
.f1:    bit 1,l
        jr z,.f2
        or 0x10
.f2:    bit 2,l
        jr z,.f3
        or 0x02
.f3:    bit 0,l
        jr z,.f4
        or 0x01
.f4:    ld (hl),a
        inc l
        jr nz,.f
        ld hl,0
        ld (m_cell),hl
        ld ix,runs
.run:   ld a,(ix + 0)           ; its page
        cp 0xFF
        jp z,.done
        nextreg 0x54,a
        inc a
        nextreg 0x55,a
        call blank              ; another size: the rim and the empty places
        ld l,(ix + 1)
        ld h,(ix + 2)
        ld (m_from),hl
        ld a,(ix + 5)
        ld (m_left),a
.pic:   call load
        call rings
        call cells
        ld hl,m_left
        dec (hl)
        jr nz,.pic
        ld de,8                 ; not-address: bytes of a run
        add ix,de
        jr .run
.done:  nextreg 0x52,10         ; not-address: the game's pages again
        nextreg 0x54,4          ; not-address
        nextreg 0x55,P_VIEW
        nextreg 0x07,0          ; speed: start-up
        ret

blank:  ld hl,OUTS * 256
        ld de,OUTS * 256 + 1
        ld (hl),0xFF
        ld bc,6 * 256 - 1       ; not-address: pages
        ldir
        ld hl,LOW1 * 256
        ld de,LOW1 * 256 + 1
        ld (hl),l
        ld bc,8 * 256 - 1       ; not-address: pages
        ldir
        ret

; the picture at m_from: its columns into OUTS and MASKS, m_from behind it
load:   ld de,(m_from)
        ld b,(ix + 3)           ; columns
        ld h,OUTS + 1
        bit 0,(ix + 6)
        jr nz,.turned
.c:     push bc
        ld b,(ix + 4)           ; lines
        ld l,1
.l:     ld a,(de)
        inc de
        cpl
        ld (hl),a
        ld a,(de)
        inc de
        set 3,h                 ; MASKS = OUTS + 8
        ld (hl),a
        res 3,h
        inc l
        djnz .l
        inc h
        pop bc
        djnz .c
        ld (m_from),de
        ret
.turned: ld a,h
        add a,b
        dec a
        ld h,a                  ; the last column first
.tc:    push bc
        ld b,(ix + 4)
        ld l,1
.tl:    push bc
        ld b,TURNED
        ld a,(de)
        inc de
        ld c,a
        ld a,(bc)
        cpl
        ld (hl),a
        ld a,(de)
        inc de
        ld c,a
        ld a,(bc)
        set 3,h
        ld (hl),a
        res 3,h
        inc l
        pop bc
        djnz .tl
        dec h
        pop bc
        djnz .tc
        ld (m_from),de
        ret

rings:  ld b,(ix + 3)
        ld d,OUTS + 1           ; the column
.c:     push bc
        ld b,(ix + 4)
        ld l,1
.l:     push bc
        ld h,d
        dec h
        ld a,(hl)               ; the dot to the left
        rra
        inc h
        ld a,(hl)
        ld e,a                  ; clear bits of the ink
        rra
        ld b,a
        inc h
        ld a,(hl)               ; to the right
        rla
        dec h
        ld a,e
        rla
        or b
        dec l
        or (hl)
        inc l
        inc l
        or (hl)
        dec l
        ld b,a                  ; B = touches the outside
        ld a,e
        cpl
        ld e,a                  ; the ink
        set 3,h
        ld c,(hl)               ; the mask
        and c
        ld c,a                  ; clear dots
        and b
        ld b,a                  ; the ring
        ld a,e
        xor (hl)
        ld e,a                  ; lines
        ld a,h
        add a,LOW1 - MASKS - 1
        ld h,a
        ld a,(ix + 6)           ; bit 7: no ring (the option, or a painted build)
        rla
        jr nc,.ring
        ld a,c
        sub b
        ld c,a
        ld b,0
.ring:  ld a,e
        or b
        ld (hl),a
        inc h
        inc h
        inc h
        inc h                   ; HIGH1
        ld (hl),c
        inc l
        pop bc
        djnz .l
        inc d
        pop bc
        djnz .c
        ret

; the picture's cells of 16 x 16, one behind the other; never across a page
cells:  ld a,(ix + 7)           ; how many cells (bits 4-6: the kind, for painting)
        and 7                   ; not-address: up to four
        ld b,a
        ld hl,(m_cell)
        ld a,l
        and 63                  ; not-address: cells of a page, less one
        add a,b
        cp 65                   ; not-address: the same
        jr c,.fits
        ld a,l
        or 63
        ld l,a
        inc hl
.fits:  ld a,(ix + 6)           ; bits 1-4: where their list begins
        and 0x7F
        rra
        add a,low .places
        ld e,a
        adc a,high .places
        sub e
        ld d,a
.cell:  push bc
        push hl
        push de
        ld a,l
        and 63
        rrca
        ld e,a
        add hl,hl
        add hl,hl
        ld a,h
        add a,P_PIC
        nextreg 0x52,a
        ld a,e
        and 0x1F
        or 0x40                 ; not-address: slot 2
        ld h,a
        ld a,e
        and 0x80
        ld l,a
        pop de
        ld a,(de)               ; its first column
        inc de
        ld c,a
        ld a,(de)               ; its first line
        inc de
        push de
        inc a
        ld e,a
        ld a,c
        add a,LOW1
        ld d,a
        ex de,hl
        ld b,16                 ; not-address: lines
.l:     push bc
        call .byte
        inc h
        call .byte
        dec h
        inc l
        pop bc
        djnz .l
        pop de
        pop hl
        inc hl
        pop bc
        djnz .cell
        ld (m_cell),hl
        ret
.places: db 0,0, 1,0, 0,8, 1,8  ; 24 x 24: they lie over each other
        db 0,0, 0,8             ; 16 x 24
        db 0,0, 2,0, 0,16, 2,16 ; 32 x 32
; eight dots: (HL) bit 0, four pages on bit 1 -> four bytes at DE
.byte:  ld c,(hl)
        set 2,h                 ; HIGH1
        ld b,(hl)
        res 2,h
        push hl
        ld h,FOUR
        ld a,4
.two:   ex af,af'
        xor a
        rl b
        rla
        rl b
        rla
        rl c
        rla
        rl c
        rla
        ld l,a
        ld a,(hl)
        ld (de),a
        inc de
        ex af,af'
        dec a
        jr nz,.two
        pop hl
        ret
m_cell: dw 0
m_from: dw 0
m_left: db 0
runs:   ds 24 * 8 + 1, 0xFF     ; written by the engine: page, address in slots 4-5, columns, lines, pictures, turned + 2 x the list of cells, cells
setup_end:
        SAVEBIN "black_raven_ways.bin",ways,ways_end-ways
        SAVEBIN "black_raven_ways2.bin",ways2,ways2_end-ways2
        SAVEBIN "black_raven_ways3.bin",ways3,ways3_end-ways3
        SAVEBIN "black_raven_code.bin",code,data_end-code
        SAVEBIN "black_raven_setup.bin",setup,setup_end-setup
        SAVEBIN "black_raven_save.bin",save,save_end-save
        SAVEBIN "black_raven_again.bin",again,again_end-again
        SAVEBIN "black_raven_first.bin",first,first_end-first
